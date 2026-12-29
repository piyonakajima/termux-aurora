#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

die() { printf 'Aurora  %s\n' "$*" >&2; exit 1; }
[[ -n ${PREFIX:-} && -x $PREFIX/bin/bash ]] && command -v pkg >/dev/null ||
    die 'Android の Termux から bash install.sh を実行してください。'

src=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
[[ -r $src/desktop/provision.sh && -r $src/bin/aurora ]] ||
    die 'リポジトリを丸ごと取得してから実行してください。'
[[ $src != *:* ]] || die 'フォルダ名にコロンを含まない場所で実行してください。'
launcher=$PREFIX/bin/aurora
check_launcher() {
    if [[ -e $launcher || -L $launcher ]]; then
        [[ -f $launcher && ! -L $launcher &&
           $(sed -n '2p' "$launcher") == '# Aurora managed launcher v1' ]] ||
            die "$launcher は Aurora の管理外です。上書きせずに終了します。"
    fi
}
check_launcher

step='Termux の依存パッケージ'
install_error() {
    local status=$?
    printf '\n%s で停止しました（終了コード %d）。\n' "$step" "$status" >&2
    printf '空き容量とネット接続、直前のメッセージを確認してください。\n  cd %q && bash start.sh help install\n' "$src" >&2
    exit "$status"
}
trap install_error ERR

# Do not run package upgrades under a live desktop or another installer.
# A first install may still need the package which provides flock.
command -v flock >/dev/null || pkg install -y util-linux
exec 9>>"$PREFIX/tmp/.aurora-install.lock"
flock -n 9 || die 'Aurora と Debian シェルを終了し、ほかのインストールが終わってから再実行してください。'
pkg install -y x11-repo
pkg install -y proot proot-distro termux-x11-nightly util-linux pulseaudio
# Check capabilities instead of relying on the version number in a package name.
install_help=$(proot-distro install --help 2>&1)
login_help=$(proot-distro login --help 2>&1)
[[ $install_help == *--name* && $login_help == *--isolated* && $login_help == *--shared-x11* ]] ||
    die 'proot-distro 5 系の --name と --shared-x11 が必要です。Termux のパッケージを更新してください。'

staging=$(mktemp -d "$PREFIX/tmp/aurora.XXXXXXXX")
cleanup() {
    rm -f -- "$staging/owner" "$staging/launcher"
    rmdir -- "$staging"
}
trap cleanup EXIT

# Check ownership without executing a single command inside an unknown container.
marker=aurora:/etc/aurora-termux-v1
step='Debian 環境の準備'
containers=$(proot-distro list --quiet)
if grep -Fxq aurora <<<"$containers"; then
    proot-distro copy "$marker" "$staging/owner" 2>/dev/null &&
        [[ -f $staging/owner && ! -L $staging/owner &&
           $(<"$staging/owner") == 'aurora-termux-v1' ]] ||
        die '同名の Debian 環境がすでにあり、Aurora の管理下と確認できません。変更せずに終了します。'
else
    proot-distro install --name aurora debian:trixie
    # Mark before apt starts so an interrupted package installation can be retried.
    printf '%s\n' aurora-termux-v1 >"$staging/owner"
    proot-distro copy "$staging/owner" "$marker"
fi

# PRoot can terminate before Debian runs its first command, sometimes with
# status 1 rather than the signal number. Confirm output as well as status.
step='PRoot と Debian の Bash の起動確認'
if ! ready=$(timeout -k 5s 45s proot-distro login aurora --isolated -- \
    /bin/bash --noprofile --norc -c 'echo aurora-bash-ready') ||
    ! grep -Fxq aurora-bash-ready <<<"${ready//$'\r'/}"; then
    dpkg-query -W -f='${Package}  ${Version}\n' proot proot-distro 2>/dev/null || :
    echo 'Debian の Bash が起動しません。Termux で次を実行し、更新後に再試行してください。' >&2
    echo '  pkg update && pkg install proot proot-distro && bash install.sh' >&2
    exit 1
fi
step='Debian のパッケージとデスクトップの検査'
proot-distro login aurora --isolated --bind "$src/desktop:/mnt" -- /bin/bash /mnt/provision.sh
step='起動コマンドの配置'
{
    printf '#!%s/bin/bash\n' "$PREFIX"
    tail -n +2 "$src/bin/aurora"
} >"$staging/launcher"
chmod 755 "$staging/launcher"
check_launcher
mv -fT -- "$staging/launcher" "$launcher"
printf '\n準備ができました。Termux:X11 の APK を入れたら、Termux で aurora を実行してください。\n'
printf '起動方法を選ぶには次のコマンドを実行してください。\n  cd %q && bash start.sh\n' "$src"
