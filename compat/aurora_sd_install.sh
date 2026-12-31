#!/data/data/com.termux/files/usr/bin/bash
# CPU and Vulkan use separate executables. A failed GPU install leaves CPU intact.
set -euo pipefail

die() { printf 'Aurora  %s\n' "$*" >&2; exit 1; }
tag=master-1352-400a530
revision=400a53052b71177602590abfb33f8a39829d7d0a
ggml=1b15aef807daf06dd5b1818970f53a1f1855fc73
mode=termux
if [[ ${1:-} == --android-cross || ${1:-} == --ci ]]; then mode=$1; shift; fi
gpu=0
name=aurora-sd
backend=CPU
if [[ ${1:-} == --gpu ]]; then gpu=1; name=aurora-sd-vulkan; backend=Vulkan; shift; fi
[[ $# == 0 && ${PREFIX:-} == /* && $PREFIX != / ]] || die '引数と Termux の保存先を確認してください。'
dest=$PREFIX/libexec/$name
bin=$dest/bin/sd-cli
jobs=4
flags=()
case $mode in
    termux)
        [[ -x $PREFIX/bin/bash ]] && command -v pkg >/dev/null || die 'Termux で実行してください。'
        case $(dpkg --print-architecture) in
            aarch64|arm64|x86_64) ;;
            *) die '画像生成には 64 ビット版の Termux が必要です。' ;;
        esac
        jobs=2
        # sd-cli links the DGL media backend even for text-to-image. Termux
        # provides posix_spawn independently of the Android target API.
        flags+=(-DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++
                -DCMAKE_EXE_LINKER_FLAGS=-landroid-spawn) ;;
    --ci)
        flags+=(-DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++) ;;
    --android-cross)
        toolchain=${ANDROID_NDK_HOME:?}/build/cmake/android.toolchain.cmake
        [[ -f $toolchain ]] || die 'Android NDK が見つかりません。'
        flags+=("-DCMAKE_TOOLCHAIN_FILE=$toolchain" -DANDROID_ABI=arm64-v8a
                -DANDROID_PLATFORM=android-28 -DANDROID_STL=c++_static) ;;
    *) die '引数を確認してください。' ;;
esac

check_cli() {
    local version devices
    version=$("$1" --version) || die 'sd-cli を起動できません。'
    [[ $version == *"commit ${revision:0:7}"* ]] || die 'sd-cli の版を確認できません。'
    echo "$version"
    if (( gpu )); then
        devices=$(timeout -k 3s 45s "$1" --list-devices) ||
            die 'Vulkan の確認に失敗しました。CPU で生成できます。'
        printf '%s\n' "$devices" | grep -Ei '^vulkan[0-9]+[[:space:]]+[^[:space:]]' ||
            die 'Vulkan 対応 GPU が見つかりません。CPU で生成できます。'
    fi
}

# A second setup should work offline, without invoking a compiler or pkg.
if [[ -e $dest || -L $dest ]]; then
    [[ -d $dest && ! -L $dest && -O $dest && -d $dest/bin && ! -L $dest/bin &&
       -f $dest/owner && ! -L $dest/owner &&
       ( $(<"$dest/owner") == "$name $revision $mode" ||
         ( $gpu == 1 && $mode == termux && $(<"$dest/owner") == "$name $revision --android-cross" ) ) &&
       -f $bin && -x $bin && ! -L $bin && -f $dest/sha256 && ! -L $dest/sha256 &&
       $(sha256sum <"$bin") == "$(<"$dest/sha256")" ]] ||
        die "$dest を確認できません。上書きせずに停止しました。保存先を確認してください。"
    if [[ $mode != --android-cross ]]; then check_cli "$bin"; fi
    exit 0
fi

if [[ $mode == termux ]]; then
    if ! command -v git >/dev/null || ! command -v clang++ >/dev/null ||
       ! command -v cmake >/dev/null || ! command -v ninja >/dev/null ||
       ! command -v flock >/dev/null || [[ ! -f $PREFIX/lib/libandroid-spawn.so ]]; then
        pkg install -y git clang cmake ninja util-linux libandroid-spawn ||
            die 'ビルド用パッケージを導入できません。Termux で pkg update 後に再試行してください。'
    fi
    if (( gpu )) && [[ ! -x $PREFIX/bin/glslc ||
                       ! -f $PREFIX/include/vulkan/vulkan.hpp ||
                       ! -f $PREFIX/include/spirv/unified1/spirv.hpp ||
                       ! -f $PREFIX/include/shaderc/shaderc.hpp ||
                       ! -f $PREFIX/lib/libshaderc_shared.so ]]; then
        pkg install -y vulkan-headers spirv-headers shaderc ||
            die 'Vulkan の開発パッケージを導入できません。Termux で pkg update 後に再試行してください。'
    fi
fi

umask 077
mkdir -p -- "$PREFIX/libexec"
exec 7<"$PREFIX/libexec"
flock -n 7 || die 'ほかの画像生成セットアップが完了するまでお待ちください。'
work=$(mktemp -d "$PREFIX/libexec/.aurora-sd.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
src=$work/src
step='画像生成エンジンの取得'
trap 'printf "Aurora  %sに失敗しました。直前のメッセージを確認してください。\n" "$step" >&2' ERR

echo "stable-diffusion.cpp を取得します（${revision:0:7}）。"
# Sparse checkout avoids the upstream gallery and optional video libraries.
# Pin the commit independently of the release tag, and only fetch ggml.
export GIT_TERMINAL_PROMPT=0
git clone -q --no-checkout --filter=blob:none --depth 1 --branch "$tag" \
    https://github.com/leejet/stable-diffusion.cpp.git "$src"
[[ $(git -C "$src" rev-parse HEAD) == "$revision" ]] || die '画像生成エンジンの版が一致しません。'
git -C "$src" sparse-checkout set --cone cmake examples ggml include src thirdparty
git -C "$src" checkout -q --detach "$revision"
git -C "$src" submodule update --init --depth 1 -- ggml
[[ $(git -C "$src/ggml" rev-parse HEAD) == "$ggml" ]] || die 'ggml の版が一致しません。'

step='画像生成エンジンのビルド'
echo "初回のみ $backend 用の sd-cli をビルドします。Termux を開いたままお待ちください。"
if (( gpu )); then
    flags+=(-DSD_VULKAN=ON -DGGML_VULKAN=ON -DGGML_VULKAN_SHADERC_SHARED=OFF)
    if [[ $mode == termux ]]; then
        # This ggml revision otherwise downloads and compiles a second copy of
        # Shaderc, glslang and SPIRV-Tools. Link the Termux release instead.
        # Use Android's system loader, not a Mesa or SDK stub in the search path.
        [[ -f /system/lib64/libvulkan.so ]] || die 'Android の Vulkan ライブラリがありません。'
        flags+=("-DVulkan_INCLUDE_DIR=$PREFIX/include" -DVulkan_LIBRARY=/system/lib64/libvulkan.so
                "-DVulkan_GLSLC_EXECUTABLE=$PREFIX/bin/glslc")
        cat >"$src/ggml/src/ggml-vulkan/cmake/shaderc.cmake" <<'CMAKE'
function(ggml_vk_add_shaderc)
    find_library(AURORA_SHADERC NAMES shaderc_shared PATHS "$ENV{PREFIX}/lib" NO_DEFAULT_PATH REQUIRED)
    add_library(ggml-vulkan::shaderc SHARED IMPORTED)
    set_target_properties(ggml-vulkan::shaderc PROPERTIES
        IMPORTED_LOCATION "${AURORA_SHADERC}"
        INTERFACE_INCLUDE_DIRECTORIES "$ENV{PREFIX}/include")
endfunction()
CMAKE
        jobs=1
    elif [[ $mode == --android-cross ]]; then
        # The NDK loader supports API 28. Use matching modern Vulkan-Hpp and
        # Vulkan C headers for ggml's optional extension declarations.
        mkdir "$work/vk"
        curl -fsSL --retry 3 --max-time 180 -o "$work/vk.tar.gz" \
            https://github.com/KhronosGroup/Vulkan-Headers/archive/refs/tags/v1.4.372.tar.gz
        echo "836b7b577972bbc7b263a0f42471dae3763f73b1c9936c07995abf53daaaa182  $work/vk.tar.gz" | sha256sum -c -
        tar -xzf "$work/vk.tar.gz" --strip-components=1 -C "$work/vk"
        sysroot=$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/linux-x86_64/sysroot
        glslc=$ANDROID_NDK_HOME/shader-tools/linux-x86_64/glslc
        "$glslc" --version
        flags+=("-DVulkan_INCLUDE_DIR=$work/vk/include"
                "-DVulkan_GLSLC_EXECUTABLE=$glslc"
                "-DVulkan_LIBRARY=$sysroot/usr/lib/aarch64-linux-android/28/libvulkan.so")
    fi
    # The top-level --parallel does not control nested ExternalProject builds.
    export CMAKE_BUILD_PARALLEL_LEVEL=$jobs
fi
# Avoid -mcpu=native on hybrid phones. Only use ARM extensions reported
# by the kernel as usable on all cores (FPHP, ASIMDHP, ASIMDDP).
if [[ $mode != --android-cross && $(uname -m) == aarch64 ]] &&
    python3 -I -B - <<'PY'
import ctypes
getauxval = ctypes.CDLL(None).getauxval
getauxval.restype = ctypes.c_ulong
need = (1 << 9) | (1 << 10) | (1 << 20)
raise SystemExit((getauxval(16) & need) != need)
PY
then
    flags+=(-DGGML_CPU_ARM_ARCH=armv8-a+fp16+dotprod)
fi
cmake -S "$src" -B "$work/build" -G Ninja -DCMAKE_BUILD_TYPE=Release \
    '-DCMAKE_C_FLAGS_RELEASE=-O2 -DNDEBUG' '-DCMAKE_CXX_FLAGS_RELEASE=-O2 -DNDEBUG' \
    -DBUILD_SHARED_LIBS=OFF -DSD_BUILD_SHARED_LIBS=OFF -DSD_BUILD_SHARED_GGML_LIB=OFF \
    -DGGML_NATIVE=OFF -DGGML_OPENMP=OFF -DGGML_CCACHE=OFF -DGGML_LTO=OFF \
    -DSD_BUILD_EXAMPLES=ON -DSD_SERVER_BUILD_FRONTEND=OFF -DSD_OPENSSL=OFF \
    -DSD_WEBP=OFF -DSD_WEBM=OFF "${flags[@]}"
cmake --build "$work/build" --target sd-cli --parallel "$jobs"

step='画像生成エンジンの動作確認'
candidate=$work/ready/bin/sd-cli
install -Dm700 "$work/build/bin/sd-cli" "$candidate"
if [[ $mode == --android-cross ]]; then
    # NDK executables cannot run directly on the Linux CI host.
    "$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-strip" --strip-unneeded "$candidate"
    python3 -I -B - "$candidate" <<'PY'
import sys
with open(sys.argv[1], "rb") as f:
    header = f.read(20)
if header[:6] != b"\x7fELF\x02\x01" or int.from_bytes(header[18:20], "little") != 183:
    raise SystemExit("Expected AArch64 ELF")
PY
else
    check_cli "$candidate"
fi
printf '%s %s %s\n' "$name" "$revision" "$mode" >"$work/ready/owner"
sha256sum <"$candidate" >"$work/ready/sha256"
mv -nT -- "$work/ready" "$dest"
[[ ! -e $work/ready ]] || die '画像生成エンジンの保存先が使用中です。上書きせずに停止しました。'
