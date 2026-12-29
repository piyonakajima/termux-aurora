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
    [[ ${AURORA_LITE:-0} != 1 ]] || compositor=off
    xfsettingsd --disable-wm-check &
    settings=$!
    xfwm4 --compositor="$compositor" --vblank=off &
    wm=$!
fi
# Bound the entire check, including slow process creation in PRoot.
if ! timeout -k 1s 12s bash -c '
    until xprop -root _NET_SUPPORTING_WM_CHECK 2>/dev/null | grep -q "0x"; do
        kill -0 "$1" 2>/dev/null || exit 1
        sleep .4
    done
' _ "$wm"; then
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
python3 -u /opt/aurora/shell.py
