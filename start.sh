#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail
src=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
source_launcher=$src/bin/aurora
[[ -r $source_launcher ]] || { echo 'bin/aurora がありません。リポジトリ全体を取得してください。' >&2; exit 1; }

if (( $# == 0 )); then
    if [[ ! -t 0 || ! -t 1 ]]; then
        echo 'Termux で bash start.sh を実行すると起動メニューが開きます。'
        echo '引数を付ける例  bash start.sh --safe --dpi 144 / bash start.sh doctor / bash start.sh help'
        exit 0
    fi
    cat <<'MENU'
Aurora
  1 通常起動       2 セーフ（144 DPI）
  3 開発環境       4 YouTube（内蔵）
  5 Debian シェル  6 診断
  7 困ったとき     8 テレビに映す
  9 ネット接続検査  0 終了
MENU
    while true; do
        read -r -p '番号を選んでください > ' choice || exit 0
        case $choice in
            1) break ;;
            2) set -- --safe --dpi 144; break ;;
            3) set -- dev; break ;;
            4) set -- youtube; break ;;
            5) set -- shell; break ;;
            6) set -- doctor; break ;;
            7) set -- help; break ;;
            8) set -- cast; break ;;
            9) set -- net; break ;;
            0) exit 0 ;;
            *) echo '0 から 9 までの数字を入力してください。' ;;
        esac
    done
fi

# Before installation the command "aurora" may belong to another project.
# Point all local help and diagnostic hints back to this checkout.
checkout_guide() {
    printf '次のコマンドはリポジトリのフォルダーで実行してください。\n  cd %q\n' "$src"
    bash "$source_launcher" "$@" 2>&1 |
        sed -E 's/aurora (help|doctor|cast|net|--|dev|shell|root|youtube|chrome|\[--)/bash start.sh \1/g'
}
case ${1:-} in
    help|-h|--help) checkout_guide "$@"; exit ;;
esac
install_hint() {
    printf '%s\nTermux で Aurora と Debian シェルを終了してから実行してください。\n  cd %q && bash install.sh\n' "$1" "$src" >&2
}
if [[ -z ${PREFIX:-} || ! -x $PREFIX/bin/bash ]] || ! command -v pkg >/dev/null; then
    install_hint 'Android の Termux から実行してください。'
    exit 1
fi

# Match install.sh exactly, including its Termux-specific interpreter path.
launcher=$PREFIX/bin/aurora
matches_checkout() {
    local expected installed
    expected=$({ printf '#!%s/bin/bash\n' "$PREFIX"; tail -n +2 "$source_launcher"; } | sha256sum) || return 1
    installed=$(sha256sum <"$launcher") || return 1
    [[ $installed == "$expected" ]]
}
if [[ -L $launcher || ( -e $launcher && ( ! -f $launcher ||
        $(sed -n '2p' "$launcher") != '# Aurora managed launcher v1' ) ) ]]; then
    install_hint "$launcher は管理外です。使用中のコマンドか確認し、名前の重複を解消してください。"
elif [[ -x $launcher ]] && matches_checkout; then
    exec "$launcher" "$@"
else
    install_hint 'この版の Aurora が見つかりません。初回の導入または更新が必要です。'
fi
if [[ ${1:-} == doctor && $# == 1 ]]; then checkout_guide doctor; exit; fi
exit 1
