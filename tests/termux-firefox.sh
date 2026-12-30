#!/bin/bash
# Native Linux ARM64 with Termux's PRoot source. This isolates its signal
# handling from Android and Termux:X11. Local test pages are the default.
set -euo pipefail
[[ -f /.dockerenv && $(uname -m) == aarch64 ]] || exit 2
src=$(mktemp -d)
chmod 755 "$src"
trap 'rm -rf -- "$src"' EXIT
git -C "$src" init -q
revision=cd02c79e0ff84db3a22616e49ad44b0cc22ef4f2
git -C "$src" fetch --depth=1 https://github.com/termux/proot.git "$revision"
git -C "$src" checkout --detach FETCH_HEAD
test "$(git -C "$src" rev-parse HEAD)" = "$revision"

# Build a Linux-only regression harness from the upstream PRoot tests.
# It adds restrictions to disposable test processes, never to the phone.
test_revision=a6d79ec24a5392307eff0bb9898bd6a8e313211d
git -C "$src" fetch -q --depth=1 https://github.com/termux/proot.git "$test_revision"
git -C "$src" show "$test_revision:tests/blocked_statx.c" >"$src/blocked_statx.c"
gcc "$src/blocked_statx.c" -o "$src/blocked_statx"
# Model the additional SIGSYS on the unused syscall number on ARM64
# reported in termux/proot#377. This is a separate, narrower test.
sed 's/^#define MY_SYS_statx 291$/#define MY_SYS_statx 0xffffffffU/' \
    "$src/blocked_statx.c" >"$src/blocked_void.c"
grep -q '^#define MY_SYS_statx 0xffffffffU$' "$src/blocked_void.c"
gcc "$src/blocked_void.c" -o "$src/blocked_void"

prepare_build() {
    # Android uses lld. GNU ld on the Linux runner lacks this layout flag.
    sed -i "s/,--rosegment,/,/" "$src/src/GNUmakefile"

    # The Linux runner lacks Android's two ashmem ioctl definitions. Neither
    # build uses /dev/ashmem. See bionic libc/kernel/uapi/linux/ashmem.h.
    mkdir -p "$src/src/linux"
    cat >"$src/src/linux/ashmem.h" <<'EOF'
#include <linux/ioctl.h>
#define ASHMEM_SET_SIZE _IOW(0x77, 3, size_t)
#define ASHMEM_GET_SIZE _IO(0x77, 4)
EOF
    sed -i '1a #include <string.h>' "$src/src/extension/ashmem_memfd/ashmem_memfd.c"
}
prepare_build
build() {
    make -s -C "$src/src" -j2 HAS_LOADER_32BIT= PROOT_UNBUNDLE_LOADER="$src/src/loader" proot
}
probe() {
    runuser -u aurora -- env -i HOME=/home/aurora LANG=C.UTF-8 PATH=/usr/bin:/bin \
        timeout -k 4s 95s "$src/src/proot" -r / -w /home/aurora \
        /usr/bin/python3 -I /src/desktop/firefox_probe.py
}

build
echo 'Termux PRoot v5.1.107.80, stock'
status=0
probe >"$src/before.log" || status=$?
cat "$src/before.log"
echo "Stock status $status"
if [[ $status == 1 ]] && [[ $(grep -c '  FONT$' "$src/before.log") == 2 ]]; then
    echo 'Reproduced the two Fold font failures'
elif (( status != 0 )); then
    echo 'Unexpected error in stock PRoot'
    exit "$status"
fi
git -C "$src" apply /src/compat/termux-proot.patch
build
echo 'Termux PRoot v5.1.107.80, deliver tagged traps'
probe

# Model the non-root login extensions and the directory-backed /dev/shm
# used by proot-distro. Do not enable --sysvipc for the private launcher.
echo 'Private desktop and YouTube rendering with proot-distro login flags'
install -d -m 700 -o aurora -g aurora "$src/links" "$src/shm"
login_probe() {
    local flags=()
    if [[ $1 == full ]]; then flags+=(PROOT_NO_SECCOMP=1); fi
    shift
    runuser -u aurora -- env -i HOME=/home/aurora LANG=C.UTF-8 PATH=/usr/bin:/bin \
        "${flags[@]}" PROOT_L2S_DIR="$src/links" timeout -k 4s 95s "$src/src/proot" \
        --kill-on-exit --link2symlink -L --change-id="$(id -u aurora):$(id -g aurora)" \
        -r / -w /home/aurora --bind="$src/shm:/dev/shm" "$@"
}
restricted_probes() {
    local trace status
    for trace in fast full; do
        echo "Restricted rendering $1 $trace"
        status=0
        login_probe "$trace" "$src/blocked_void" --trap "$src/blocked_statx" --trap \
            /usr/bin/python3 -I - --youtube </src/desktop/firefox_probe.py >"$src/result" || status=$?
        cat "$src/result"
        echo "Restricted rendering $1 $trace status $status"
        if [[ $1 == 5.1.107.80 && $trace == full && $status == 1 ]]; then
            # Older kernels may also pass. Accept only the reproduced failure.
            grep -q 'errno=38 stage=launch-cwd' "$src/result"
        else
            (( status == 0 ))
            grep -q 'Firefox 描画（YouTube 互換）  OK$' "$src/result"
        fi
    done
}
restricted_probes 5.1.107.80

# Keep the installed Play loader ABI. v5.1.107.96 includes the Android
# syscall accounting fix 6b2b7ccc and still uses .80's ARM64 loader.
private=a179d3e8a4e045aaa1fb8cc3284f23509d96d353
grep -Fxq "revision=$private" /src/firefox.sh
git -C "$src" fetch -q --depth=1 https://github.com/termux/proot.git "$private"
git -C "$src" diff --exit-code "$revision" "$private" -- src/loader src/arch.h src/execve/exit.c
git -C "$src" checkout -q -f --detach "$private"
git -C "$src" clean -qfdx -- src/
prepare_build
git -C "$src" apply /src/compat/termux-proot.patch
build
restricted_probes 5.1.107.96
login_probe fast /usr/bin/python3 -I /src/desktop/firefox_probe.py --check

# Unlike statx, glibc can issue these calls in a new thread while signals
# are blocked. Compare a restricted Linux runner with the phone's report.
for call in set_robust_list rseq; do
    case "$call" in
        set_robust_list) number=99 ;;
        rseq) number=293 ;;
    esac
    sed "s/^#define MY_SYS_statx 291$/#define MY_SYS_statx $number/" \
        "$src/blocked_statx.c" >"$src/blocked_$call.c"
    grep -Fxq "#define MY_SYS_statx $number" "$src/blocked_$call.c"
    gcc "$src/blocked_$call.c" -o "$src/blocked_$call"
    for trace in fast full; do
        echo "Thread startup comparison $call $trace"
        status=0
        login_probe "$trace" "$src/blocked_$call" --trap \
            /usr/bin/python3 -I - --youtube </src/desktop/firefox_probe.py >"$src/thread-result" || status=$?
        cat "$src/thread-result"
        if (( status != 0 )); then
            # This deliberately broken setup can lose more than one child.
            # The probe sorts signals, so a sibling's 11 can precede SIGSYS.
            # Require the SIGSYS result and missing PNG in this control only.
            [[ $status == 76 ]]
            grep -Eq 'PNG=なし (child-signal=11 )?child-signal=31( |$)' "$src/thread-result"
            echo "Reproduced Firefox child SIGSYS for $call $trace (status $status)"
        fi
    done
done

# The tracee struct changes. Rebuild every object against the new header.
git -C "$src" checkout -q -f --detach "$private"
git -C "$src" clean -qfdx -- src/
prepare_build
git -C "$src" apply /src/compat/termux-proot.patch
git -C "$src" apply /src/compat/thread-registration.patch
build
echo 'Thread startup regression with full tracing'
restricted=("$src/blocked_set_robust_list" --trap "$src/blocked_rseq" --trap
            "$src/blocked_void" --trap "$src/blocked_statx" --trap)
# A registration of length zero must fail. Check that the guest still
# receives ENOSYS after the first denial and a normal EINVAL without it.
cat >"$src/registration.c" <<'EOF'
#include <errno.h>
#include <sys/syscall.h>
#include <unistd.h>
int main(int argc, char **argv) {
    int expected = argc == 2 ? ENOSYS : EINVAL;
    for (int i = 0; i < 3; i++) {
        if (syscall(SYS_set_robust_list, NULL, 0) != -1 || errno != expected)
            return 1;
    }
    return 0;
}
EOF
gcc "$src/registration.c" -o "$src/registration"
login_probe full "$src/registration"
login_probe full "${restricted[@]}" "$src/registration" restricted
echo 'Verified ENOSYS in restricted guest and native error otherwise'
echo 'Repeat the isolated set_robust_list test with the fix'
login_probe full "$src/blocked_set_robust_list" --trap /usr/bin/python3 -I - --youtube \
    </src/desktop/firefox_probe.py
echo 'Combine all four restrictions for Firefox'
login_probe full "${restricted[@]}" /usr/bin/python3 -I - --youtube \
    </src/desktop/firefox_probe.py

echo 'Check the SIGSYS retry with full PRoot tracing'
login_probe full /usr/bin/python3 -I /src/desktop/firefox_probe.py --youtube

for trace in fast full; do
    echo "Restricted X11 with private PRoot 5.1.107.96 $trace"
    runuser -u aurora -- env -i HOME=/home/aurora LANG=C.UTF-8 PATH=/usr/bin:/bin \
        TEST_PROOT="$src/src/proot" TEST_RESTRICTED="$src" TEST_TRACE="$trace" \
        TEST_YOUTUBE="${TEST_YOUTUBE:-0}" \
        timeout -k 5s 125s xvfb-run -a -s '-screen 0 1080x1400x24' \
        dbus-run-session -- bash /src/tests/firefox-arm64.sh
done

# Verify the official Play loader's symbol table against the APK packaging
# recipe. Read metadata only. Never launch an Android binary on this runner.
source /src/compat/play-loader.sh
die() { echo "$*" >&2; exit 1; }
reference="$src/play.so"
curl -qfsSL --retry 2 --proto '=https' --proto-redir '=https' --max-time 45 \
    --max-filesize 1048576 -o "$reference" \
    https://github.com/termux-play-store/termux-packages/releases/download/proot-2026.06.21-r1/libproot-loader-aarch64-5.1.107.80-0.so
prepare_play_loader "$reference" "$src"
echo 'Play loader symbols verified'
