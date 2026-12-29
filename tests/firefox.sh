#!/usr/bin/env bash
# Exercise the checkout-only launcher in a fake Termux, without network or X11.
set -euo pipefail
src=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
t=$(mktemp -d)
trap 'rm -rf -- "$t"' EXIT
repo="$t/checkout with spaces"
unset PROOT_NO_SECCOMP
export PREFIX="$t/usr" HOME="$t/home" TEST_LOG="$t/log"
export PATH="$PREFIX/bin:$PATH"
mkdir -p "$HOME" "$PREFIX/tmp" "$PREFIX/bin" "$repo/bin" "$repo/compat" "$repo/desktop"
cp "$src/firefox.sh" "$repo/"
cp "$src/compat/termux-proot.patch" "$src/compat/thread-registration.patch" "$src/compat/play-loader.sh" "$repo/compat/"
cp "$src/compat/retry-firefox.sh" "$repo/compat/"
touch "$repo/desktop/firefox_probe.py"
ln -s "$(command -v bash)" "$PREFIX/bin/bash"
for util in clang gawk; do ln -s /bin/true "$PREFIX/bin/$util"; done
cat >"$PREFIX/bin/proot-distro" <<'MOCK'
#!/bin/bash
set -eu
[[ $1 == copy && $2 == aurora:/etc/aurora-termux-v1 ]]
echo "${OWNER:-aurora-termux-v1}" >"$3"
MOCK
printf '#!/bin/bash\necho aarch64\n' > "$PREFIX/bin/uname"
printf '#!/bin/bash\nexit 121\n' > "$PREFIX/bin/proot"
cat >"$PREFIX/bin/git" <<'MOCK'
#!/bin/bash
set -eu
if [[ $1 != -C ]]; then
    case "$*" in
        "remote get-url origin") echo "${REMOTE_URL:-https://github.com/piyonakajima/termux-aurora.git}" ;;
        "symbolic-ref --short HEAD") echo main ;;
        "status --porcelain") printf %s "${DIRTY:-}" ;;
        "fetch --no-tags origin refs/heads/main") echo fetch >>"$TEST_LOG" ;;
        "rev-parse HEAD") if [[ -f $PREFIX/updated ]]; then echo new; else echo old; fi ;;
        "rev-parse FETCH_HEAD") echo "${UPSTREAM:-new}" ;;
        "merge --ff-only FETCH_HEAD") touch "$PREFIX/updated"; echo merge >>"$TEST_LOG" ;;
        *) exit 11 ;;
    esac
    exit 0
fi
case "$3" in
    init) mkdir -p "$2/src/loader" "$2/src/extension/ashmem_memfd"
        touch "$2/src/extension/ashmem_memfd/ashmem_memfd.c" "$2/src/GNUmakefile" ;;
    fetch) [[ $7 == a179d3e8a4e045aaa1fb8cc3284f23509d96d353 ]]
        echo "$7" > "$2/revision" ;;
    checkout) ;;
    rev-parse) cat "$2/revision" ;;
    apply) [[ -s $4 ]] ;;
    *) exit 9 ;;
esac
MOCK
cat >"$PREFIX/bin/make" <<'MOCK'
#!/bin/bash
set -eu
[[ $1 == -s && $2 == -C && $3 == "$PREFIX"/libexec/.aurora-build.*/src ]]
if [[ -f ${PREFIX%/usr}/applib/libproot-loader.so ]]; then
    [[ "$*" == *"PROOT_UNBUNDLE_LOADER=${PREFIX%/usr}/applib -o loader/loader proot" ]]
else
    [[ "$*" == *"PROOT_UNBUNDLE_LOADER=$PREFIX/libexec/aurora-firefox-"* ]]
fi
echo make >> "$TEST_LOG"
[[ -z ${FAIL_BUILD:-} ]] || exit 9
cp /bin/true "$3/proot"
cp /bin/true "$3/loader/loader"
MOCK
cat >"$repo/bin/aurora" <<'MOCK'
set -eu
[[ $(command -v proot) == "$PD_PROOT_BIN" && $PD_PROOT_BIN == "$PREFIX"/libexec/aurora-firefox-*/proot ]]
[[ -x ${PD_PROOT_BIN%/*}/loader || -f ${PREFIX%/usr}/applib/libproot-loader.so ]]
if [[ -f $PREFIX/updated ]]; then unset FAIL_TEST SLOW_TEST; fi
if [[ -n ${PROOT_NO_SECCOMP:-} ]]; then
    echo "slow $*" >> "$TEST_LOG"
    [[ $1 != net ]] || exit "${SLOW_TEST:-0}"
else
    echo "$*" >> "$TEST_LOG"
fi
if [[ $1 == net ]]; then exit "${FAIL_TEST:-0}"; fi
[[ $* == 'youtube --compat --no-sysvipc' || $* == '--safe --dpi 144 --no-sysvipc' ]]
MOCK
printf '#!/bin/bash\necho 5.1.107.80\n' > "$PREFIX/bin/dpkg-query"
chmod +x "$PREFIX/bin/"{uname,proot,git,make,dpkg-query,proot-distro}
cd "$repo"
expect_error() { if bash firefox.sh "$@" >"$t/out" 2>&1; then echo "Unexpected success: $*" >&2; exit 1; fi; }
expect_error --unsafe
expect_error --check url
expect_error --desktop --check
OWNER=foreign expect_error --check
grep -q 'Debian 環境' "$t/out"
exec 8>>"$PREFIX/tmp/.aurora-display.lock"
flock -n 8
expect_error
expect_error --desktop
[[ ! -e $TEST_LOG ]]
FAIL_BUILD=yes expect_error --check
[[ $(cat "$TEST_LOG") == make ]]
! compgen -G "$PREFIX/libexec/.aurora-build.*" >/dev/null || exit 1
: >"$TEST_LOG"
bash firefox.sh --check >"$t/out"
grep -Fq '専用の PRoot 5.1.107.96 で文字描画' "$t/out"
[[ $(cat "$TEST_LOG") == $'make\nnet --firefox --no-sysvipc --check' ]]
flock -u 8
: >"$TEST_LOG"
FAIL_TEST=1 expect_error --desktop
[[ $(cat "$TEST_LOG") == 'net --firefox --no-sysvipc --desktop' ]]
: >"$TEST_LOG"
FAIL_TEST=1 expect_error
grep -q 'aurora --safe --dpi 144' "$t/out"
[[ $(cat "$TEST_LOG") == 'net --firefox --no-sysvipc --youtube' ]]
: >"$TEST_LOG"
bash firefox.sh
[[ $(cat "$TEST_LOG") == $'net --firefox --no-sysvipc --youtube\nyoutube --compat --no-sysvipc' ]]
: >"$TEST_LOG"
echo '# unrelated menu copy update' >>firefox.sh
bash firefox.sh --desktop
[[ $(cat "$TEST_LOG") == $'net --firefox --no-sysvipc --desktop\n--safe --dpi 144 --no-sysvipc' ]]
: >"$TEST_LOG"
FAIL_TEST=76 bash firefox.sh
[[ $(cat "$TEST_LOG") == $'net --firefox --no-sysvipc --youtube\nslow net --firefox --no-sysvipc --youtube\nslow youtube --compat --no-sysvipc' ]]
: >"$TEST_LOG"
FAIL_TEST=76 SLOW_TEST=76 expect_error --desktop
[[ $(cat "$TEST_LOG") == $'net --firefox --no-sysvipc --desktop\nslow net --firefox --no-sysvipc --desktop' ]]
: >"$TEST_LOG"
PROOT_NO_SECCOMP=1 SLOW_TEST=76 expect_error --check
[[ $(cat "$TEST_LOG") == 'slow net --firefox --no-sysvipc --check' ]]
: >"$TEST_LOG"
FAIL_TEST=76 SLOW_TEST=77 expect_error
grep -Fq 'FF2 fast=SIGSYS full=TIMEOUT31' "$t/out"
[[ $(wc -l <"$TEST_LOG") == 2 ]]
: >"$TEST_LOG"
FAIL_TEST=77 bash firefox.sh >"$t/out"
grep -Fxq 'slow youtube --compat --no-sysvipc' "$TEST_LOG"

# Simulate the interactive update prompt without ever using the network.
mkdir .git
python3 - <<'PY'
import os, pty, subprocess
from pathlib import Path
log = Path(os.environ['TEST_LOG'])
def retry(keys, **options):
    log.write_text('')
    master, slave = pty.openpty()
    try:
        os.write(master, keys)
        result = subprocess.run(['bash', 'firefox.sh'], timeout=8, stdin=slave, stdout=slave,
                                stderr=slave, env=dict(os.environ, FAIL_TEST='76', SLOW_TEST='77', **options))
        return result.returncode, log.read_text().splitlines()
    finally:
        os.close(master)
        os.close(slave)
for keys, env in [(b'q\n', {}), (b'\n', {'DIRTY':' M local'}), (b'\n', {'REMOTE_URL':'other'})]:
    code, lines = retry(keys, **env)
    assert code == 1 and len(lines) == 2, (code, lines)
code, lines = retry(b'\nq\n', UPSTREAM='old')
assert code == 1 and lines[2:] == ['fetch'], (code, lines)
code, lines = retry(b'\n')
assert code == 0 and lines[2:] == ['fetch', 'merge', 'net --firefox --no-sysvipc --youtube',
                                  'youtube --compat --no-sysvipc'], (code, lines)
PY
rm "$PREFIX/updated"
# Play verifies the selected settings first, without crashing the fast tab.
# The genuine metadata verification is covered separately by play-loader.sh.
mkdir -p "$t/applib"
touch "$t/applib/libproot-loader.so"
echo 'prepare_play_loader() { :; }' >"$repo/compat/play-loader.sh"
: >"$TEST_LOG"
bash firefox.sh >"$t/out"
[[ $(cat "$TEST_LOG") == $'make\nslow net --firefox --no-sysvipc --youtube\nslow youtube --compat --no-sysvipc' ]]
: >"$TEST_LOG"
SLOW_TEST=77 expect_error
grep -Fq 'FF2 full=TIMEOUT31' "$t/out"
[[ $(cat "$TEST_LOG") == 'slow net --firefox --no-sysvipc --youtube' ]]
[[ -z ${PROOT_NO_SECCOMP:-} ]]
[[ $(command -v proot) == "$PREFIX/bin/proot" ]]
grep -q 'exit 121' "$PREFIX/bin/proot"
echo "Private PRoot launcher tests passed."
