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
  9 ネット接続検査 10 Firefox 描画検査
 11 Firefox 対応デスクトップ
 12 Firefox 対応デスクトップ＋YouTube
 13 Codex にログイン（Android 版 Chrome）
 14 24時間AI自律稼働（デスクトップ不要）
 15 クラスタ管理（GPU 測定）
 16 ローカルAI（Qwen）
 17 Aurora Draw（画像生成）
 18 AI ワールド（ダンジョン・住人）
  0 終了
11 と 12 は ARM64 で標準の PRoot が 5.1.107.80 の場合に使えます。
初回は Firefox 専用に 5.1.107.96 をビルドします。標準版は残ります。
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
            10) set -- net --firefox; break ;;
            11) set -- firefox --desktop; break ;;
            12) set -- firefox; break ;;
            13) set -- dev phone; break ;;
            14) set -- auto; break ;;
            15) set -- cluster; break ;;
            16) set -- llm; break ;;
            17) set -- draw; break ;;
            18) set -- world; break ;;
            0) exit 0 ;;
            *) echo '0 から 18 までの数字を入力してください。' ;;
        esac
    done
fi

# Before installation the command "aurora" may belong to another project.
# Point all local help and diagnostic hints back to this checkout.
checkout_guide() {
    printf '次のコマンドはリポジトリのフォルダーで実行してください。\n  cd %q\n' "$src"
    bash "$source_launcher" "$@" 2>&1 |
        sed -E 's/aurora (help|doctor|cast|net|--|dev|auto|cluster|llm|draw|world|shell|root|youtube|chrome|\[--)/bash start.sh \1/g'
}
case ${1:-} in
    help|-h|--help)
        checkout_guide "$@"
        if [[ -z ${2:-} || $2 == browser ]]; then
            echo '描画検査で両方 FONT の場合は、PRoot 5.1.107.80 なら bash start.sh firefox --desktop を試せます。'
        fi
        exit ;;
esac
install_hint() {
    printf '%s\nTermux で Aurora と Debian シェルを終了してから実行してください。\n  cd %q && bash install.sh\n' "$1" "$src" >&2
}
if [[ -z ${PREFIX:-} || ! -x $PREFIX/bin/bash ]] || ! command -v pkg >/dev/null; then
    install_hint 'Android の Termux から実行してください。'
    exit 1
fi

# These are standalone checkout tools. In particular, a git pull must not
# force a full package installation just to diagnose an older installation.
case ${1:-} in
    firefox)
        shift
        exec bash "$src/firefox.sh" "$@" ;;
    net)
        exec bash "$source_launcher" "$@" ;;
    cluster|llm|draw|world)
        if [[ -n ${2:-} && $2 != --* ]]; then exec bash "$source_launcher" "$@"; fi ;;
    dev)
        if [[ ${2:-} == phone ]]; then exec bash "$source_launcher" "$@"; fi ;;
esac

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
elif [[ ${1:-} == world && -x $launcher ]]; then
    echo 'Aurora と Debian シェルを終了してから、次のコマンドで AI ワールドを導入してください。' >&2
    printf '  cd %q && bash install.sh --desktop-only && aurora world\n' "$src" >&2
    exit 1
elif [[ ${1:-} == draw && -x $launcher ]]; then
    echo 'Aurora と Debian シェルを終了してから、次のコマンドで画像生成を導入してください。' >&2
    printf '  cd %q && bash install.sh --desktop-only && aurora draw setup && aurora draw\n' "$src" >&2
    exit 1
elif [[ ${1:-} == llm && -x $launcher ]]; then
    echo 'Aurora と Debian シェルを終了してから、次のコマンドで Qwen を導入してください。' >&2
    printf '  cd %q && bash install.sh --desktop-only && aurora llm setup && aurora llm\n' "$src" >&2
    exit 1
elif [[ ${1:-} == cluster && -x $launcher ]]; then
    echo 'クラスタ管理にはデスクトップの更新が必要です。Aurora と Debian シェルを終了してください。' >&2
    printf '  cd %q && bash install.sh --desktop-only && aurora cluster\n' "$src" >&2
    exit 1
elif [[ ${1:-} == auto && -x $launcher ]]; then
    echo 'AI 開発の更新が必要です。自律稼働中なら aurora auto stop で停止し、Aurora と Debian シェルを終了してください。' >&2
    printf '  cd %q && bash install.sh --dev-only && aurora auto\n' "$src" >&2
else
    install_hint 'この版の Aurora が見つかりません。初回の導入または更新が必要です。'
fi
if [[ ${1:-} == doctor && $# == 1 ]]; then checkout_guide doctor; exit; fi
exit 1
