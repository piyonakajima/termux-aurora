#!/bin/bash
set -euo pipefail
cd "$HOME"
# Start only the services the shell needs. No xfdesktop, second panel or display manager.
xfconf-query -c xsettings -p /Xft/DPI -n -t int -s "${AURORA_DPI:-110}"
compositor=on
[[ ${AURORA_LITE:-0} != 1 ]] || compositor=off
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
xfsettingsd --disable-wm-check &
settings=$!
xfwm4 --compositor="$compositor" --vblank=off &
wm=$!
for _ in {1..80}; do
    if xprop -root _NET_SUPPORTING_WM_CHECK 2>/dev/null | grep -q '0x'; then break; fi
    kill -0 "$wm" 2>/dev/null || { echo 'Xfwm を起動できませんでした。' >&2; exit 1; }
    sleep .1
done
if command -v fcitx5 >/dev/null && [[ -f "$HOME/.config/aurora/ime" ]]; then
    export GTK_IM_MODULE=fcitx QT_IM_MODULE=fcitx XMODIFIERS=@im=fcitx
    fcitx5 -d
fi
python3 /opt/aurora/shell.py
