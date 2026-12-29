#!/bin/bash
# Runs as the Debian desktop user. Only "install" downloads packages.
set -euo pipefail
prefix=${HOME:?}/.local
export PATH="$prefix/bin:$PATH"
tools=(claude codex cmux)

usage() {
    cat <<'HELP'
aurora-dev [tmux]                          開発用の tmux に接続
aurora-dev install [claude|codex|cmux]     省略時は 3 つをインストール
aurora-dev doctor                          インストール状態を確認
aurora-dev verify [claude|codex]           初期画面を検査
aurora-dev live [claude|codex]             ファイル読み取りを試す（利用枠を消費）
aurora-dev files                           Codex ファイルモード（シェルなし）
aurora-dev claude|codex|cmux               現在のディレクトリで起動
HELP
}

missing() {
    case $1 in
        node|npm|tmux) echo "$1 がありません。Termux で aurora dev install を実行してください。" >&2 ;;
        *) echo "$1 がありません。Debian で aurora-dev install $1 を実行してください。" >&2 ;;
    esac
}

check_version() {
    local name=$1 flag=--version output
    [[ $name != tmux ]] || flag=-V
    type -P "$name" >/dev/null || { missing "$name"; return 1; }
    # Do not print command output, paths, account details or project data.
    if output=$(timeout -k 1s 8s "$name" "$flag" </dev/null 2>/dev/null); then
        if [[ $output =~ [0-9]+\.[0-9]+(\.[0-9]+)?[a-z]? ]]; then
            printf '%s  %s\n' "$name" "${BASH_REMATCH[0]}"
        else
            printf '%s  OK\n' "$name"
        fi
    else
        echo "$name の起動を確認できません。$name $flag で確認してください。" >&2
        return 1
    fi
}

install_one() {
    local name=$1 package bin="$prefix/bin/$1" target
    case $name in
        claude) package=@anthropic-ai/claude-code ;;
        codex) package=@openai/codex ;;
        cmux) package=cmux ;;
        *) usage >&2; return 2 ;;
    esac
    # Only npm's link to this exact package may be replaced on update.
    if [[ -e $bin || -L $bin ]]; then
        target=$(readlink -m -- "$bin") || return 1
        if [[ ! -L $bin || $target != "$prefix/lib/node_modules/$package/"* ]]; then
            echo "~/.local/bin/$name は別のインストールで使用中です。変更しません。" >&2
            return 1
        fi
    fi
    echo "$package をインストールします。"
    npm install --global --prefix "$prefix" --include=optional --no-fund --no-audit "$package" ||
        { echo "再試行するには aurora-dev install $name を実行してください。" >&2; return 1; }
    [[ -x $bin ]] || { missing "$name"; return 1; }
    check_version "$name"
}

workspace() {
    type -P tmux >/dev/null || { missing tmux; return 127; }
    if ! tmux list-sessions -F '#S' 2>/dev/null | grep -Fx aurora >/dev/null; then
        local dir=$PWD
        if [[ $dir == "$HOME" ]]; then
            dir=$HOME/Projects
            mkdir -p -- "$dir"
        fi
        # tmux also expands its own #(...) formats in -c, even in quoted argv.
        tmux new-session -d -s aurora -c "${dir//#/##}" \; set-option -t 'aurora' mouse on
    fi
    if [[ -n ${TMUX:-} ]]; then
        exec tmux switch-client -t 'aurora'
    fi
    exec tmux attach-session -t 'aurora'
}

if (( $# > 1 )); then
    (( $# == 2 )) || { usage >&2; exit 2; }
    case $1 in
        install) ;;
        verify|live) [[ $2 == claude || $2 == codex ]] || { usage >&2; exit 2; } ;;
        *) usage >&2; exit 2 ;;
    esac
fi
case ${1-tmux} in
    tmux) workspace ;;
    files)
        (( EUID != 0 )) || { echo 'Debian の一般ユーザーで実行してください。' >&2; exit 1; }
        type -P codex >/dev/null || { missing codex; exit 127; }
        exec /usr/bin/python3 -I /opt/aurora/codex_files.py
        ;;
    claude|codex|cmux)
        type -P "$1" >/dev/null || { missing "$1"; exit 127; }
        # Keep the interactive session inside this PRoot lifetime. A shared
        # app server may fail to create its socket or outlive the terminal.
        if [[ $1 == codex ]]; then exec codex --no-daemon; fi
        exec "$1"
        ;;
    install)
        (( EUID != 0 )) || { echo 'Debian の一般ユーザーで実行してください。' >&2; exit 1; }
        shift
        if (( $# )); then tools=("$1"); fi
        # Keep npm and postinstall hooks away from the current repository.
        cd /
        type -P npm >/dev/null || { missing npm; exit 1; }
        result=0
        for name in "${tools[@]}"; do install_one "$name" || result=$?; done
        exit "$result"
        ;;
    verify|live)
        (( EUID != 0 )) || { echo 'Debian の一般ユーザーで実行してください。' >&2; exit 1; }
        script=agent_probe.py
        [[ $1 != live ]] || script=agent_live.py
        shift
        exec /usr/bin/python3 -I "/opt/aurora/$script" "$@"
        ;;
    doctor)
        cd /
        result=0
        for name in node npm tmux "${tools[@]}"; do check_version "$name" || result=1; done
        exit "$result"
        ;;
    -h|--help) usage ;;
    *) usage >&2; exit 2 ;;
esac
