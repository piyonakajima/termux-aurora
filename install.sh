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

# firefox.sh --enable has already tested this exact build. This update must
# not run pkg/apt, which could replace the working Termux PRoot or Firefox.
browser_only=0
selective=0
if [[ $# == 1 && ( $1 == --dev-only || $1 == --desktop-only ) ]]; then
    selective=1
elif (( $# )); then
    [[ $# == 1 && $1 == --firefox-only && -r $src/desktop/browser.py &&
       ${PD_PROOT_BIN:-} == "$PREFIX"/libexec/*/proot ]] ||
        die '導入は bash install.sh、Firefox の設定は bash firefox.sh --enable を実行してください。'
    dest=${PD_PROOT_BIN%/proot}
    [[ ${dest%/*} == "$PREFIX/libexec" && ${dest##*/} =~ ^aurora-firefox-a179d3e8a4e0-[a-f0-9]{12}$ &&
       -d $dest && -O $dest && ! -L $dest && -f $PD_PROOT_BIN && -x $PD_PROOT_BIN && ! -L $PD_PROOT_BIN ]] ||
        die '専用の PRoot を確認できません。'
    browser_only=1
fi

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
if ! command -v flock >/dev/null; then
    (( ! browser_only && ! selective )) || die 'flock がありません。bash install.sh を実行してください。'
    pkg install -y util-linux
fi
exec 9>>"$PREFIX/tmp/.aurora-install.lock"
flock -n 9 || die 'Aurora と Debian シェルを終了し、ほかのインストールが終わってから再実行してください。'
if (( ! browser_only && ! selective )); then
    pkg install -y x11-repo
    pkg install -y proot proot-distro termux-x11-nightly util-linux pulseaudio python openssl-tool
    # Check capabilities instead of relying on the version number in a package name.
    install_help=$(proot-distro install --help 2>&1)
    login_help=$(proot-distro login --help 2>&1)
    [[ $install_help == *--name* && $login_help == *--isolated* && $login_help == *--shared-x11* ]] ||
        die 'proot-distro 5 系の --name と --shared-x11 が必要です。Termux のパッケージを更新してください。'
fi

staging=$(mktemp -d "$PREFIX/tmp/aurora.XXXXXXXX")
host_modules=(aurora_gpu.py aurora_batch.py aurora_lan.py aurora_compare.py aurora_cluster.py
              aurora_model.py aurora_inference.py aurora_bridge.py aurora_llm.py
              aurora_sd_model.py aurora_taesd.py aurora_sd_log.py aurora_sd_install.sh aurora_draw.py)
cleanup() {
    rm -f -- "$staging/owner" "$staging/launcher" "$staging/firefox" "$staging/traffic.dex"
    rm -f -- "${host_modules[@]/#/$staging/}"
    rmdir -- "$staging"
}
trap cleanup EXIT

# Use the same pinned, read-only helper in both normal and selective updates.
step='通信速度メーターの検査'
digest=$(sed -n 's/^traffic_sha=//p' "$src/bin/aurora")
base64 -d <"$src/compat/traffic.dex.b64" >"$staging/traffic.dex"
[[ $digest =~ ^[a-f0-9]{64}$ && $(sha256sum <"$staging/traffic.dex") == "$digest "* ]] ||
    die '通信速度メーターのファイルを確認できません。リポジトリを更新してください。'
chmod 400 "$staging/traffic.dex"
step='クラスタ管理の準備'
for module in "${host_modules[@]}"; do install -m 644 "$src/compat/$module" "$staging/$module"; done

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
    (( ! browser_only && ! selective )) || die '既存の Aurora が見つかりません。bash install.sh を実行してください。'
    proot-distro install --name aurora debian:trixie
    # Mark before apt starts so an interrupted package installation can be retried.
    printf '%s\n' aurora-termux-v1 >"$staging/owner"
    proot-distro copy "$staging/owner" "$marker"
fi

if (( selective )); then
    step='デスクトップの更新'
    marker=aurora-dev-ready
    if [[ $1 == --desktop-only ]]; then marker=aurora-desktop-ready; fi
    ready=$(proot-distro login aurora --isolated --bind "$src/desktop:/mnt" -- /bin/bash /mnt/provision.sh "$1")
    grep -Fxq "$marker" <<<"${ready//$'\r'/}" || die '更新を確認できませんでした。'
elif (( browser_only )); then
    step='Firefox の起動設定の更新'
    loader=${PREFIX%/usr}/applib/libproot-loader.so
    if [[ ! -f $loader ]]; then loader=$dest/loader; fi
    fingerprint=$(sha256sum "$PD_PROOT_BIN" "$loader" | sha256sum)
    trace=fast
    if [[ -n ${PROOT_NO_SECCOMP:-} ]]; then trace=full; fi
    printf '%s %s %s\n' "${dest##*/}" "$trace" "${fingerprint:0:64}" >"$staging/firefox"
    # Check imports against the installed desktop and replace just its launcher
    # module. Leave the old module in place if the check fails.
    ready=$(proot-distro login aurora --isolated --no-sysvipc --bind "$src/desktop:/mnt" -- /bin/bash -se <<'GUEST'
live=/opt/aurora
[[ -d $live && ! -L $live && -f $live/browser.py && ! -L $live/browser.py && -f $live/start.sh ]]
cd "$live"
python3 -B -c 'import runpy; runpy.run_path("/mnt/browser.py")'
tmp=$(mktemp .browser.XXXXXXXX)
trap 'rm -f -- "$tmp"' EXIT
install -m 644 /mnt/browser.py "$tmp"
mv -fT -- "$tmp" browser.py
echo aurora-browser-ready
GUEST
    )
    grep -Fxq aurora-browser-ready <<<"${ready//$'\r'/}" ||
        die 'Firefox の起動設定を更新できませんでした。'
else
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
fi
step='起動コマンドの配置'
{
    printf '#!%s/bin/bash\n' "$PREFIX"
    tail -n +2 "$src/bin/aurora"
} >"$staging/launcher"
chmod 755 "$staging/launcher"
check_launcher
mkdir -p "$PREFIX/libexec"
mv -fT -- "$staging/traffic.dex" "$PREFIX/libexec/aurora-traffic.dex"
for module in "${host_modules[@]}"; do
    mv -fT -- "$staging/$module" "$PREFIX/libexec/$module"
done
mv -fT -- "$staging/launcher" "$launcher"
if (( browser_only )); then
    mv -fT -- "$staging/firefox" "$PREFIX/libexec/aurora-firefox.conf"
    echo '設定を保存しました。次回から aurora で Firefox の互換設定を使います。'
    exit 0
fi
if (( selective )); then
    if [[ $1 == --desktop-only ]]; then
        echo 'Firefox とデスクトップを更新しました。GPU 測定は aurora cluster、Qwen は aurora llm setup、画像生成は aurora draw setup で導入します。'
        command -v python3 >/dev/null || echo 'GPU の測定には Termux で pkg install python を実行してください。'
    else
        echo 'AI 開発を更新しました。Termux で aurora dev を実行してください。'
    fi
    exit 0
fi
printf '\n準備ができました。Termux:X11 の APK を入れたら、Termux で aurora を実行してください。\n'
printf '起動方法を選ぶには次のコマンドを実行してください。\n  cd %q && bash start.sh\n' "$src"
