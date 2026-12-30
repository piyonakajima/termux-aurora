#!/bin/bash
# Runs as the Debian desktop user. Only "install" downloads packages.
set -euo pipefail
prefix=${HOME:?}/.local
export PATH="$prefix/bin:$PATH"
tools=(claude codex)

usage() {
    cat <<'HELP'
aurora-dev [tmux]                          開発用の tmux に接続
aurora-dev login                           Codex にデバイスコードでログイン
aurora-dev status                          Codex のログイン状態を確認
aurora-dev pair                            tmux で Codex と読み取り専用の Codex を起動
aurora-dev mix                             tmux で Codex と Claude Code を起動
aurora-dev review                          読み取り専用の Codex を起動
aurora-dev install [claude|codex|cmux]     省略時は Claude Code と Codex をインストール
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

codex_status() (
    # Keep the project's config and command output out of the status indicator.
    cd / || exit 2
    type -P codex >/dev/null || exit 127
    # A failed credential read can also exit 1. Only the CLI's signed-out
    # message should start a new login. Never capture or print account data.
    local -a result
    if NO_COLOR=1 timeout -k 1s 8s codex login status </dev/null 2>&1 |
        LC_ALL=C grep -Eix 'Not logged in[.]?[[:space:]]*' >/dev/null; then
        exit 0
    else
        result=("${PIPESTATUS[@]}")
    fi
    (( result[0] == 0 )) && exit 0
    (( result[0] == 1 && result[1] == 0 )) && exit 1
    exit 2
)

ensure_codex() {
    local status=0
    codex_status || status=$?
    case $status in
        0)
            if [[ $1 == login ]]; then echo 'Codex にログイン済みです。'; fi
            return 0 ;;
        127) missing codex; return 127 ;;
        2)
            echo 'ログイン状態を確認できません。Debian の端末で codex login status をお試しください。' >&2
            if [[ $1 != login ]]; then
                echo 'デバイスコードでログインするには aurora-dev login を実行してください。' >&2
                return 2
            fi ;;
    esac
    if [[ ! -t 0 || ! -t 1 || ! -t 2 ]]; then
        echo '対話型の端末で aurora-dev login を実行してください。' >&2
        return 2
    fi
    echo 'ChatGPT の「設定」→「セキュリティ」でデバイスコードによるログインを有効にしてください。'
    echo 'この端末に表示される OpenAI 公式のリンクをスマホのブラウザで開き、コードを入力します。'
    echo 'コードは他の人に教えず、この端末を開いたままにしてください。'
    (cd / && codex login --device-auth)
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
    status)
        status=0
        codex_status || status=$?
        case $status in
            0) echo 'Codex ログイン済み' ;;
            1) echo 'Codex 未ログイン' ;;
            127) echo 'Codex 未導入' ;;
            *) echo 'Codex のログイン状態を確認できません。' ;;
        esac
        exit "$status"
        ;;
    login) ensure_codex login ;;
    pair|mix)
        type -P tmux >/dev/null || { missing tmux; exit 127; }
        if [[ $1 == mix ]] && ! type -P claude >/dev/null; then missing claude; exit 127; fi
        ensure_codex "$1"
        exec /usr/bin/python3 -I /opt/aurora/team.py "$1"
        ;;
    files)
        (( EUID != 0 )) || { echo 'Debian の一般ユーザーで実行してください。' >&2; exit 1; }
        ensure_codex files
        exec /usr/bin/python3 -I /opt/aurora/codex_files.py
        ;;
    codex|review)
        ensure_codex "$1"
        # Keep the interactive session inside this PRoot lifetime. A shared
        # app server may fail to create its socket or outlive the terminal.
        if [[ $1 == review ]]; then exec codex --no-daemon --sandbox read-only; fi
        exec codex --no-daemon
        ;;
    claude|cmux)
        type -P "$1" >/dev/null || { missing "$1"; exit 127; }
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
