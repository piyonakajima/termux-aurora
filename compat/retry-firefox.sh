#!/data/data/com.termux/files/usr/bin/bash
# Interactive, one user gesture per update. No background polling or uploads.
set -euo pipefail
[[ -t 0 && -t 1 ]] || exit 1
src=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
cd "$src"
echo 'デスクトップだけ使う場合は aurora --safe --dpi 144 を実行できます。'
while true; do
    read -r -p 'Enter で GitHub から更新を取得して再検査、q で終了 > ' choice || exit 1
    [[ -z $choice ]] || exit 1
    origin=$(git remote get-url origin)
    case ${origin%.git} in
        https://github.com/piyonakajima/termux-aurora|git@github.com:piyonakajima/termux-aurora) ;;
        *) echo '取得元が異なるため更新しません。' >&2; exit 1 ;;
    esac
    branch=$(git symbolic-ref --short HEAD)
    changes=$(git status --porcelain)
    if [[ $branch != main || -n $changes ]]; then
        echo 'main 以外のブランチかローカルの変更があります。作業内容を残して終了します。' >&2
        exit 1
    fi
    if ! GIT_TERMINAL_PROMPT=0 git fetch --no-tags origin refs/heads/main; then
        echo '更新を取得できませんでした。通信状態を確認してください。' >&2
        continue
    fi
    if [[ $(git rev-parse HEAD) == "$(git rev-parse FETCH_HEAD)" ]]; then
        echo '新しい修正はまだありません。'
        continue
    fi
    git merge --ff-only FETCH_HEAD
    [[ $(git rev-parse HEAD) == "$(git rev-parse FETCH_HEAD)" ]] || exit 1
    exec bash "$src/firefox.sh"
done
