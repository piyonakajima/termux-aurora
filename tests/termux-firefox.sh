#!/bin/bash
# Native Linux ARM64 with Termux's PRoot source. This isolates its signal
# handling from Android, Termux:X11 and the network.
set -euo pipefail
[[ -f /.dockerenv && $(uname -m) == aarch64 ]] || exit 2
src=$(mktemp -d)
chmod 755 "$src"
trap 'rm -rf -- "$src"' EXIT
git -C "$src" init -q
revision=99b8563e8ed3aa05470578ad1336c4e0c2a1be87
git -C "$src" fetch --depth=1 https://github.com/termux/proot.git "$revision"
git -C "$src" checkout --detach FETCH_HEAD
test "$(git -C "$src" rev-parse HEAD)" = "$revision"

build() {
    make -s -C "$src/src" -j2 HAS_LOADER_32BIT= PROOT_UNBUNDLE_LOADER="$src/src/loader" proot
}
probe() {
    runuser -u aurora -- env -i HOME=/home/aurora LANG=C.UTF-8 PATH=/usr/bin:/bin \
        timeout -k 4s 95s "$src/src/proot" -r / -w /home/aurora \
        /usr/bin/python3 -I /src/desktop/firefox_probe.py
}

build
echo 'Termux PRoot v5.1.107.106, stock'
status=0
probe >"$src/before.log" || status=$?
cat "$src/before.log"
echo "Stock status $status"
git -C "$src" apply /src/compat/termux-proot.patch
build
echo 'Termux PRoot v5.1.107.106, deliver tagged traps'
probe
