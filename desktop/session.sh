#!/bin/bash
set -euo pipefail
cd "$HOME"
wm=
settings=
cleanup() {
    for child in "$settings" "$wm"; do
        if [[ -n $child ]]; then
            kill "$child" 2>/dev/null || :
        fi
    done
}
trap cleanup EXIT
# Exit 75 asks start.sh for a single Openbox/Tk attempt after cleanup.
recover() {
    echo "$1" >&2
    cleanup
    # Give our own WM time to release SubstructureRedirect before starting Openbox.
    for _ in {1..20}; do
        kill -0 "$wm" 2>/dev/null || break
        sleep .1
    done
    trap - EXIT
    exit 75
}
if [[ ${AURORA_SAFE:-0} == 1 ]]; then
    manager=Openbox
    echo '[2/4] X11 に接続しました。Openbox を起動します。'
    # Openbox does not run an XSettings daemon. Give Xft clients the same
    # density as Tk, even if the X server ignored the initial -dpi flag.
    timeout -k 1s 4s xrdb -merge -nocpp <<EOF || echo "Xft の DPI を変更できませんでした。" >&2
Xft.dpi: ${AURORA_DPI:-110}
Xft.antialias: 1
Xft.hinting: 1
Xft.hintstyle: hintslight
EOF
    openbox --sm-disable --config-file /opt/aurora/openbox.xml &
    wm=$!
else
    manager=Xfwm
    echo '[2/4] X11 に接続しました。Xfwm を起動します。'
    # New profiles already have the requested DPI. Apply it to existing profiles too.
    (
        timeout -k 2s 10s xfconf-query -c xsettings -p /Xft/DPI -n -t int -s "${AURORA_DPI:-110}" ||
            echo "DPI の設定を反映できませんでした。保存済みの設定で続けます。" >&2
    ) &
    compositor=on
    if [[ ${AURORA_LITE:-0} == 1 ]]; then
        compositor=off
        # Xfwm and GTK probe GLX even with the compositor switched off.
        export GDK_GL=disable
    fi
    xfsettingsd --disable-wm-check &
    settings=$!
    xfwm4 --compositor="$compositor" --vblank=off &
    wm=$!
fi
# Bound the entire check, including slow process creation in PRoot.
check=0
timeout -k 1s 12s bash -c '
    until owner=$(xprop -root _NET_SUPPORTING_WM_CHECK 2>/dev/null) &&
        [[ $owner =~ (0x[[:xdigit:]]+)$ ]] &&
        xprop -id "${BASH_REMATCH[1]}" _NET_SUPPORTING_WM_CHECK 2>/dev/null | grep -Fq "window id # ${BASH_REMATCH[1]}"; do
        kill -0 "$1" 2>/dev/null || exit 1
        sleep .4
    done
' _ "$wm" || check=$?
if (( check )); then
    case $check in 129|130|143) exit "$check" ;; esac
    if [[ $manager == Xfwm ]]; then
        recover 'Xfwm の起動を確認できません。'
    fi
    kill -0 "$wm" 2>/dev/null || { echo "$manager が終了しました。" >&2; exit 1; }
    echo "$manager の起動を確認できません。デスクトップの起動を続けます。" >&2
fi
if [[ ${AURORA_SAFE:-0} == 1 ]]; then
    echo '[3/4] 互換モードで壁紙と Dock を読み込みます。'
    python3 -u /opt/aurora/recovery.py
    exit
fi
if command -v fcitx5 >/dev/null && [[ -f "$HOME/.config/aurora/ime" ]]; then
    export GTK_IM_MODULE=fcitx QT_IM_MODULE=fcitx XMODIFIERS=@im=fcitx
    fcitx5 -d
fi
echo '[3/4] GTK を読み込みます。'
status=0
python3 -u /opt/aurora/shell.py || status=$?
if (( status == 128 + 14 )); then
    recover 'GTK の画面接続（15 秒）またはデスクトップの準備（25 秒）が時間内に完了しませんでした。'
elif (( status == 75 )); then
    recover 'GTK でデスクトップを作成できません。'
fi
exit "$status"
