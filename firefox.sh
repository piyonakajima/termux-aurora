#!/data/data/com.termux/files/usr/bin/bash
# Opt-in, checkout-only launcher. Use an independently built PRoot for this
# process tree only. No replacement of the package, user shell or Firefox.
set -euo pipefail
die() { echo "$*" >&2; exit 1; }
case ${1:-} in
    --check) mode=check ;;
    --desktop) mode=desktop ;;
    "") mode=youtube ;;
    *) die '使い方  bash firefox.sh [--check|--desktop]' ;;
esac
(( $# <= 1 )) || die '使い方  bash firefox.sh [--check|--desktop]'
[[ -n ${PREFIX:-} && -x $PREFIX/bin/proot-distro && -x $PREFIX/bin/bash ]] ||
    die 'Aurora を導入済みの Termux から実行してください。'
[[ $(uname -m) == aarch64 ]] || die 'この検査は ARM64 端末用です。'
src=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
patch=$src/compat/termux-proot.patch
[[ -f $patch && -r $src/compat/play-loader.sh && -r $src/bin/aurora && -r $src/desktop/firefox_probe.py ]] ||
    die 'termux-aurora のフォルダー全体を更新してください。'
if [[ $mode != check ]]; then
    [[ ! -L $PREFIX/tmp/.aurora-display.lock ]] || die '画面のロックファイルを確認してください。'
    flock -n "$PREFIX/tmp/.aurora-display.lock" true ||
        die '作業を保存して Aurora からログアウトしてください。検査だけなら bash firefox.sh --check で実行できます。'
fi
# The private build includes Termux's fix for ENOSYS during full tracing.
# Keep the installed package and the Google Play loader at .80.
revision=a179d3e8a4e045aaa1fb8cc3284f23509d96d353
version=$(dpkg-query -W -f='${Version}' proot)
[[ $version == 5.1.107.80 || $version == 5.1.107.80-* ]] ||
    die "この起動方法は PRoot 5.1.107.80 用です。インストール済みの $version は変更しません。"
play=${PREFIX%/usr}/applib/libproot-loader.so
build() (
    umask 077
    mkdir -p "$PREFIX/libexec"
    tmp=$(mktemp -d "$PREFIX/libexec/.aurora-build.XXXXXXXX")
    trap 'rm -rf -- "$tmp"' EXIT
    echo 'Firefox 専用に Termux 公式の PRoot 5.1.107.96 を GitHub から取得します。'
    git -C "$tmp" init -q
    git -C "$tmp" fetch -q --depth=1 https://github.com/termux/proot.git "$revision"
    git -C "$tmp" checkout -q --detach FETCH_HEAD
    [[ $(git -C "$tmp" rev-parse HEAD) == "$revision" ]] || die 'PRoot のソースを確認できません。'
    git -C "$tmp" apply "$patch"
    echo 'Firefox 専用の PRoot を端末上でビルドします。標準の proot は変更しません。'
    # Match the Termux package's include-string.patch for modern clang.
    sed -i '1a #include <string.h>' "$tmp/src/extension/ashmem_memfd/ashmem_memfd.c"
    sed -i 's/| awk -f loader/| gawk -f loader/' "$tmp/src/GNUmakefile"
    opts=()
    loader=$dest
    if [[ -f $play ]]; then
        source "$src/compat/play-loader.sh"
        prepare_play_loader "$play" "$tmp"
        loader=${play%/*}
        opts+=(-o loader/loader)
    fi
    if ! CPPFLAGS="-DARG_MAX=131072" make -s -C "$tmp/src" -j2 CC=clang HAS_LOADER_32BIT= \
            PROOT_WITH_LIBANDROID_SHMEM=true PROOT_UNBUNDLE_LOADER="$loader" "${opts[@]}" proot \
            >"$tmp/build.log" 2>&1; then
        tail -n 15 "$tmp/build.log" >&2
        die '専用の PRoot を作成できません。標準の proot はそのまま使えます。'
    fi
    mkdir "$tmp/bin"
    install -m 700 "$tmp/src/proot" "$tmp/bin/"
    if [[ ! -f $play ]]; then install -m 700 "$tmp/src/loader/loader" "$tmp/bin/"; fi
    "$tmp/bin/proot" --version >/dev/null
    mv -T -- "$tmp/bin" "$dest"
)

# Menu changes must not trigger another toolchain download or compilation.
digest=$({
    declare -f build
    cat "$patch" "$src/compat/play-loader.sh"
    if [[ -f $play ]]; then sha256sum <"$play"; fi
} | sha256sum)
dest=$PREFIX/libexec/aurora-firefox-${revision:0:12}-${digest:0:12}
if [[ ! -e $dest && ! -L $dest ]]; then
    # Check the same ownership marker as bin/aurora *before* requesting any
    # packages. Do not run guest code to identify an unrelated container.
    (
        dir=$(mktemp -d "$PREFIX/tmp/aurora.XXXXXXXX")
        trap 'rm -f -- "$dir/owner"; rmdir -- "$dir"' EXIT
        proot-distro copy aurora:/etc/aurora-termux-v1 "$dir/owner" 2>/dev/null &&
            [[ -f $dir/owner && ! -L $dir/owner && $(<"$dir/owner") == 'aurora-termux-v1' ]] ||
            die 'Aurora の Debian 環境を確認できません。bash start.sh help install を確認してください。'
    )
    if ! command -v clang >/dev/null || ! command -v make >/dev/null ||
            ! command -v readelf >/dev/null || ! command -v gawk >/dev/null; then
        printf '%s\n' '初回はビルド用のパッケージが必要です。ダウンロード容量を確認してから進めてください。'
        pkg install clang make gawk
        [[ $(dpkg-query -W -f='${Version}' proot) == "$version" ]] ||
            die 'PRoot の版が変わりました。通常の aurora net --firefox で再度確認してください。'
    fi
    build
fi
[[ ! -L $dest && -d $dest && -O $dest && -x $dest/proot && ( -f $play || -x $dest/loader ) &&
   ! -L $dest/proot && ! -L $dest/loader ]] || die '専用の PRoot を確認できません。'
export PATH="$dest:$PATH" PD_PROOT_BIN="$dest/proot"
echo '専用の PRoot 5.1.107.96 で文字描画を確認します。'
# Use the same IPC settings as the session. On Play builds the linker
# may reject PRoot's --shm-helper before Firefox has rendered anything.
probe=(bash "$src/bin/aurora" net --firefox --no-sysvipc "--$mode")
status=0
"${probe[@]}" || status=$?
# 76 is firefox_probe.SIGSYS_EXIT. Switch only PRoot's syscall tracking
# optimization, never the Firefox sandbox, Android policy or system PRoot.
if [[ $status == 76 && -z ${PROOT_NO_SECCOMP:-} ]]; then
    echo 'PRoot の高速化を使わずにもう一度検査します。少し時間がかかります。'
    export PROOT_NO_SECCOMP=1
    status=0
    "${probe[@]}" || status=$?
    if (( status == 0 )); then
        echo '通常の追跡方式で描画できました。この起動に限って同じ設定を使います。'
    fi
fi
if (( status != 0 )); then
    echo '描画検査に失敗しました。YouTube は開いていません。' >&2
    die '通常のデスクトップだけ使う場合は aurora --safe --dpi 144 を実行してください。'
fi
[[ $mode != check ]] || exit 0
if [[ $mode == desktop ]]; then
    echo '専用の PRoot でデスクトップを起動します。ブラウザは Dock から開けます。'
    exec bash "$src/bin/aurora" --safe --dpi 144 --no-sysvipc
fi
echo 'Aurora の中で YouTube を開きます。'
exec bash "$src/bin/aurora" youtube --compat --no-sysvipc
