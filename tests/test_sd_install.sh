#!/usr/bin/env bash
# Offline installer check with real Git submodules and a mock compiler.
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
export HOME=$tmp/home PREFIX="$tmp/test prefix" GIT_CONFIG_NOSYSTEM=1 GIT_ALLOW_PROTOCOL=file
export GIT_AUTHOR_NAME=test GIT_COMMITTER_NAME=test GIT_AUTHOR_EMAIL=test@example.org GIT_COMMITTER_EMAIL=test@example.org
mkdir -p "$HOME" "$PREFIX/bin" "$PREFIX/lib"
for repo in ggml sd; do
    git init -q "$tmp/$repo"
    mkdir -p "$tmp/$repo"/{src,assets}
    touch "$tmp/$repo"/{src,assets}/test
    if [[ $repo == ggml ]]; then
        mkdir -p "$tmp/ggml/src/ggml-vulkan/cmake"
        touch "$tmp/ggml/src/ggml-vulkan/cmake/shaderc.cmake"
    fi
    git -C "$tmp/$repo" add .
    git -C "$tmp/$repo" commit -qm initial
done
git -C "$tmp/sd" submodule add -q "file://$tmp/ggml" ggml
git -C "$tmp/sd" commit -qm submodule
git -C "$tmp/sd" tag "$(sed -n 's/^tag=//p' "$root/compat/aurora_sd_install.sh")"
export revision
revision=$(git -C "$tmp/sd" rev-parse HEAD)
ggml=$(git -C "$tmp/ggml" rev-parse HEAD)
export fake_vulkan="$tmp/libvulkan.so"
touch "$fake_vulkan"
sed -e "s/^revision=.*/revision=$revision/" -e "s/^ggml=.*/ggml=$ggml/" \
    -e "s|https://github.com/leejet/stable-diffusion.cpp.git|file://$tmp/sd|" \
    -e "s|/system/lib64/libvulkan.so|$fake_vulkan|g" \
    "$root/compat/aurora_sd_install.sh" >"$tmp/install.sh"
ln -s "$(command -v bash)" "$PREFIX/bin/bash"
cat >"$PREFIX/bin/cmake" <<'MOCK'
#!/usr/bin/env bash
set -eu
printf '%s\n' "$*" >>"$PREFIX/log"
if [[ $1 == -S ]]; then
    [[ -f $2/ggml/src/test && ! -e $2/assets/test ]]
    [[ $* == *-DSD_OPENSSL=OFF* && $* == *-DGGML_OPENMP=OFF* && $* == *-landroid-spawn* ]]
    if [[ ${GPU_TEST:-} ]]; then
        [[ $* == *-DSD_VULKAN=ON* && $* == *-DGGML_VULKAN=ON* &&
           $* == *"-DVulkan_GLSLC_EXECUTABLE=$PREFIX/bin/glslc"* &&
           $* == *"-DVulkan_INCLUDE_DIR=$PREFIX/include"* && $* == *"-DVulkan_LIBRARY=$fake_vulkan"* ]]
        grep -q shaderc_shared "$2/ggml/src/ggml-vulkan/cmake/shaderc.cmake"
    else
        [[ $* != *-DSD_VULKAN=ON* ]]
    fi
else
    if [[ ${GPU_TEST:-} ]]; then
        [[ $* == *'--target sd-cli --parallel 1'* && $CMAKE_BUILD_PARALLEL_LEVEL == 1 ]]
    else
        [[ $* == *'--target sd-cli --parallel 2'* ]]
    fi
    [[ -z ${FAIL_BUILD:-} ]]
    mkdir -p "$2/bin"
    cat >"$2/bin/sd-cli" <<'CLI'
#!/usr/bin/env bash
case $1 in
    --version) echo "stable-diffusion.cpp version test, commit ${revision:0:7}" ;;
    --list-devices)
        printf 'CPU\tHost processor\n'
        if [[ ! ${NO_GPU:-} ]]; then printf 'Vulkan0\tAdreno Test\n'; fi ;;
    *) exit 2 ;;
esac
CLI
fi
MOCK
printf '#!/usr/bin/env bash\necho aarch64\n' >"$PREFIX/bin/dpkg"
printf '#!/usr/bin/env bash\necho pkg "$@" >>"$PREFIX/log"\n' >"$PREFIX/bin/pkg"
chmod +x "$PREFIX/bin/"{cmake,dpkg,pkg}
export PATH="$PREFIX/bin:$PATH"
dest=$PREFIX/libexec/aurora-sd
mkdir -p "$dest"
echo original >"$dest/data"
if bash "$tmp/install.sh"; then exit 1; fi
[[ $(<"$dest/data") == original && ! -f $PREFIX/log ]]
mv "$dest" "$tmp/foreign"
if FAIL_BUILD=yes bash "$tmp/install.sh"; then exit 1; fi
[[ ! -e $dest && -z $(find "$PREFIX/libexec" -name '.aurora-sd.*') ]]
bash "$tmp/install.sh"
[[ -x $dest/bin/sd-cli && $(<"$PREFIX/log") == *'pkg install -y '* ]]
gpu=$PREFIX/libexec/aurora-sd-vulkan
before=$(sha256sum "$dest"/{bin/sd-cli,owner,sha256})
if bash "$tmp/install.sh" --gpu --unknown; then exit 1; fi
if GPU_TEST=1 FAIL_BUILD=yes bash "$tmp/install.sh" --gpu; then exit 1; fi
if GPU_TEST=1 NO_GPU=1 bash "$tmp/install.sh" --gpu; then exit 1; fi
[[ ! -e $gpu && -z $(find "$PREFIX/libexec" -name '.aurora-sd.*') ]]
GPU_TEST=1 bash "$tmp/install.sh" --gpu
[[ -x $gpu/bin/sd-cli && $(<"$gpu/owner") == "aurora-sd-vulkan $revision termux" ]]
grep -Fq 'pkg install -y vulkan-headers spirv-headers shaderc' "$PREFIX/log"
[[ $before == "$(sha256sum "$dest"/{bin/sd-cli,owner,sha256})" ]]
# No source, package installer or compiler needed once the binary is verified.
mv "$tmp/sd" "$tmp/offline"
mv "$PREFIX/log" "$tmp/built"
bash "$tmp/install.sh"
GPU_TEST=1 bash "$tmp/install.sh" --gpu
echo "aurora-sd-vulkan $revision --android-cross" >"$gpu/owner"
GPU_TEST=1 bash "$tmp/install.sh" --gpu
if GPU_TEST=1 NO_GPU=1 bash "$tmp/install.sh" --gpu; then exit 1; fi
echo changed >>"$gpu/bin/sd-cli"
if GPU_TEST=1 bash "$tmp/install.sh" --gpu; then exit 1; fi
bash "$tmp/install.sh"
[[ ! -e $PREFIX/log ]]
echo changed >>"$dest/bin/sd-cli"
if bash "$tmp/install.sh"; then exit 1; fi
[[ ! -e $PREFIX/log ]]
echo 'Offline Termux sd-cli install and recovery tests passed.'
