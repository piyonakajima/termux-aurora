#!/bin/bash
# Native Linux ARM64 with Termux's PRoot source. This isolates its signal
# handling from Android, Termux:X11 and the network.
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
runuser -u aurora -- env -i HOME=/home/aurora LANG=C.UTF-8 PATH=/usr/bin:/bin \
    PROOT_L2S_DIR="$src/links" timeout -k 4s 95s "$src/src/proot" \
    --kill-on-exit --link2symlink -L --change-id="$(id -u aurora):$(id -g aurora)" \
    -r / -w /home/aurora --bind="$src/shm:/dev/shm" \
    /usr/bin/python3 -I /src/desktop/firefox_probe.py --check

echo 'Check the SIGSYS retry with full PRoot tracing'
runuser -u aurora -- env -i HOME=/home/aurora LANG=C.UTF-8 PATH=/usr/bin:/bin \
    PROOT_NO_SECCOMP=1 PROOT_L2S_DIR="$src/links" timeout -k 4s 95s "$src/src/proot" \
    --kill-on-exit --link2symlink -L --change-id="$(id -u aurora):$(id -g aurora)" \
    -r / -w /home/aurora --bind="$src/shm:/dev/shm" \
    /usr/bin/python3 -I /src/desktop/firefox_probe.py --youtube

runuser -u aurora -- env -i HOME=/home/aurora LANG=C.UTF-8 PATH=/usr/bin:/bin \
    TEST_PROOT="$src/src/proot" timeout -k 5s 110s xvfb-run -a -s '-screen 0 1080x1400x24' \
    dbus-run-session -- bash /src/tests/firefox-arm64.sh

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
