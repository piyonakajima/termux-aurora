#!/usr/bin/env bash
# Exercise the Play recipe with our own ELF fixture and no Android or network.
set -euo pipefail
t=$(mktemp -d)
trap 'rm -rf -- "$t"' EXIT
src=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
mkdir -p "$t/src/loader" "$t/src/execve"
die() { echo "$*" >&2; exit 1; }
echo 'return getenv("PROOT_LOADER") ?: PROOT_UNBUNDLE_LOADER "/loader";' > "$t/src/execve/enter.c"
echo 'void pokedata_workaround(void) {} int main(void) { return 0; }' | cc -x c - -o "$t/ref"
hash=$(sha256sum <"$t/ref")
sed -E "s/local digest=[a-f0-9]+/local digest=${hash:0:64}/" "$src/compat/play-loader.sh" >"$t/play.sh"
source "$t/play.sh"
curl() {
    [[ ${@: -2:1} == "$t/src/loader/loader" ]] || exit 1
    cp "$t/ref" "$t/src/loader/loader"
}
prepare_play_loader "$t/ref" "$t"
cp "$t/ref" "$t/stripped"
strip "$t/stripped"
before=$(sha256sum <"$t/stripped")
prepare_play_loader "$t/stripped" "$t"
[[ $before == "$(sha256sum <"$t/stripped")" ]]
cmp "$t/src/loader/loader" "$t/ref"
if (prepare_play_loader /bin/true "$t") 2>/dev/null; then exit 1; fi
echo "Play loader metadata checks passed."
