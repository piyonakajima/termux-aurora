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
git -C "$src" apply /src/compat/termux-proot.patch
build
echo 'Termux PRoot v5.1.107.80, deliver tagged traps'
probe

runuser -u aurora -- env -i HOME=/home/aurora LANG=C.UTF-8 PATH=/usr/bin:/bin \
    TEST_PROOT="$src/src/proot" timeout -k 5s 110s xvfb-run -a -s '-screen 0 1080x1400x24' \
    dbus-run-session -- bash /src/tests/firefox-arm64.sh
