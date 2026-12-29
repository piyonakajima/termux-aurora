#!/usr/bin/env bash
# Exercise the checkout-only launcher in a fake Termux, without network or X11.
set -euo pipefail
src=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
t=$(mktemp -d)
trap 'rm -rf -- "$t"' EXIT
repo="$t/checkout with spaces"
export PREFIX="$t/usr" HOME="$t/home" TEST_LOG="$t/log"
export PATH="$PREFIX/bin:$PATH"
mkdir -p "$HOME" "$PREFIX/tmp" "$PREFIX/bin" "$repo/bin" "$repo/compat" "$repo/desktop"
cp "$src/firefox.sh" "$repo/"
cp "$src/compat/termux-proot.patch" "$src/compat/play-loader.sh" "$repo/compat/"
touch "$repo/desktop/firefox_probe.py"
ln -s "$(command -v bash)" "$PREFIX/bin/bash"
for util in clang proot-distro gawk; do ln -s /bin/true "$PREFIX/bin/$util"; done
printf '#!/bin/bash\necho aarch64\n' > "$PREFIX/bin/uname"
printf '#!/bin/bash\nexit 121\n' > "$PREFIX/bin/proot"
cat >"$PREFIX/bin/git" <<'MOCK'
#!/bin/bash
set -eu
case "$3" in
    init) mkdir -p "$2/src/loader" "$2/src/extension/ashmem_memfd"
        touch "$2/src/extension/ashmem_memfd/ashmem_memfd.c" "$2/src/GNUmakefile" ;;
    fetch) echo "$7" > "$2/revision" ;;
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
[[ "$*" == *"PROOT_UNBUNDLE_LOADER=$PREFIX/libexec/aurora-firefox-"* ]]
echo make >> "$TEST_LOG"
[[ -z ${FAIL_BUILD:-} ]] || exit 9
cp /bin/true "$3/proot"
cp /bin/true "$3/loader/loader"
MOCK
cat >"$repo/bin/aurora" <<'MOCK'
set -eu
[[ $(command -v proot) == "$PD_PROOT_BIN" && $PD_PROOT_BIN == "$PREFIX"/libexec/aurora-firefox-*/proot ]]
[[ -x ${PD_PROOT_BIN%/*}/loader ]]
echo "$*" >> "$TEST_LOG"
if [[ $1 == net ]]; then exit "${FAIL_TEST:-0}"; fi
[[ $* == 'youtube --compat --no-sysvipc' ]]
MOCK
printf '#!/bin/bash\necho 5.1.107.80\n' > "$PREFIX/bin/dpkg-query"
chmod +x "$PREFIX/bin/"{uname,proot,git,make,dpkg-query}
cd "$repo"
expect_error() { if bash firefox.sh "$@" >"$t/out" 2>&1; then echo "Unexpected success: $*" >&2; exit 1; fi; }
expect_error --unsafe
expect_error --check url
exec 8>>"$PREFIX/tmp/.aurora-display.lock"
flock -n 8
expect_error
[[ ! -e $TEST_LOG ]]
FAIL_BUILD=yes expect_error --check
[[ $(cat "$TEST_LOG") == make ]]
! compgen -G "$PREFIX/libexec/.aurora-build.*" >/dev/null || exit 1
: >"$TEST_LOG"
bash firefox.sh --check
[[ $(cat "$TEST_LOG") == $'make\nnet --firefox' ]]
flock -u 8
: >"$TEST_LOG"
FAIL_TEST=1 expect_error
[[ $(cat "$TEST_LOG") == 'net --firefox' ]]
: >"$TEST_LOG"
bash firefox.sh
[[ $(cat "$TEST_LOG") == $'net --firefox\nyoutube --compat --no-sysvipc' ]]
[[ $(command -v proot) == "$PREFIX/bin/proot" ]]
grep -q 'exit 121' "$PREFIX/bin/proot"
echo "Private PRoot launcher tests passed."
