#!/bin/bash
set -euo pipefail
cd "$HOME"
# Start only the services the shell needs. No xfdesktop, second panel or display manager.
echo '[2/4] X11 に接続しました。ウインドウマネージャーを起動します。'
# Do not let a blocked settings service hold up the desktop. A new profile
# already has the requested DPI. Existing profiles get the override below.
(
    timeout -k 2s 10s xfconf-query -c xsettings -p /Xft/DPI -n -t int -s "${AURORA_DPI:-110}" ||
        echo "DPI の設定を反映できませんでした。保存済みの設定で続けます。" >&2
) &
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
ready=0
for _ in {1..45}; do
    if timeout -k 1s 3s xprop -root _NET_SUPPORTING_WM_CHECK 2>/dev/null | grep -q '0x'; then
        ready=1
        break
    fi
    kill -0 "$wm" 2>/dev/null || { echo 'Xfwm を起動できませんでした。' >&2; exit 1; }
    sleep .2
done
if (( ! ready )); then
    echo 'Xfwm の起動を確認できません。デスクトップの起動を続けます。' >&2
fi
if command -v fcitx5 >/dev/null && [[ -f "$HOME/.config/aurora/ime" ]]; then
    export GTK_IM_MODULE=fcitx QT_IM_MODULE=fcitx XMODIFIERS=@im=fcitx
    fcitx5 -d
fi
echo '[3/4] 壁紙と Dock を読み込みます。'
python3 -u /opt/aurora/shell.py
