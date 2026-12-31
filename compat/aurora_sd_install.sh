#!/data/data/com.termux/files/usr/bin/bash
# Opt-in, CPU-only sd-cli for the Termux host. No model or prompt is involved.
set -euo pipefail

die() { printf 'Aurora  %s\n' "$*" >&2; exit 1; }
tag=master-1352-400a530
revision=400a53052b71177602590abfb33f8a39829d7d0a
ggml=1b15aef807daf06dd5b1818970f53a1f1855fc73
mode=${1:-termux}
[[ $# -le 1 && ${PREFIX:-} == /* && $PREFIX != / ]] || die 'Termux の保存先を確認してください。'
dest=$PREFIX/libexec/aurora-sd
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

# A second setup should work offline, without invoking a compiler or pkg.
if [[ -e $dest || -L $dest ]]; then
    [[ -d $dest && ! -L $dest && -O $dest && -d $dest/bin && ! -L $dest/bin &&
       -f $dest/owner && ! -L $dest/owner && $(<"$dest/owner") == "aurora-sd $revision $mode" &&
       -f $bin && -x $bin && ! -L $bin && -f $dest/sha256 && ! -L $dest/sha256 &&
       $(sha256sum <"$bin") == "$(<"$dest/sha256")" ]] ||
        die "$dest を確認できません。上書きせずに停止しました。保存先を確認してください。"
    if [[ $mode != --android-cross ]]; then "$bin" --version; fi
    exit 0
fi

if [[ $mode == termux ]]; then
    if ! command -v git >/dev/null || ! command -v clang++ >/dev/null ||
       ! command -v cmake >/dev/null || ! command -v ninja >/dev/null ||
       ! command -v flock >/dev/null || [[ ! -f $PREFIX/lib/libandroid-spawn.so ]]; then
        pkg install -y git clang cmake ninja util-linux libandroid-spawn ||
            die 'ビルド用パッケージを導入できません。Termux で pkg update 後に再試行してください。'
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
echo '初回のみ CPU 用の sd-cli をビルドします。Termux を開いたままお待ちください。'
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
    python3 -I -B - "$candidate" <<'PY'
import sys
with open(sys.argv[1], "rb") as f:
    header = f.read(20)
if header[:6] != b"\x7fELF\x02\x01" or int.from_bytes(header[18:20], "little") != 183:
    raise SystemExit("Expected AArch64 ELF")
PY
else
    version=$("$candidate" --version)
    [[ $version == *"commit ${revision:0:7}"* ]] || die 'sd-cli の版を確認できません。'
    echo "$version"
fi
printf 'aurora-sd %s %s\n' "$revision" "$mode" >"$work/ready/owner"
sha256sum <"$candidate" >"$work/ready/sha256"
mv -nT -- "$work/ready" "$dest"
[[ ! -e $work/ready ]] || die '画像生成エンジンの保存先が使用中です。上書きせずに停止しました。'
