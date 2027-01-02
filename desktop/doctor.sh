#!/bin/bash
set -euo pipefail
printf 'Debian  %s  %s\n' "$(< /etc/debian_version)" "$(dpkg --print-architecture)"
dpkg-query -W -f='${Package}  ${Version}\n' python3 libgtk-3-0t64 xfwm4 openbox firefox-esr links2 libavcodec61 libpulse0 2>/dev/null || :
result=0
for cmd in dbus-run-session xprop xrdb xdpyinfo xwininfo xfsettingsd xfwm4 xfconf-query xfce4-terminal openbox xterm links2 \
    thunar mousepad firefox-esr ristretto xfce4-settings-manager pactl git ssh tmux rg; do
    command -v "$cmd" >/dev/null || { echo "$cmd が見つかりません。"; result=1; }
done
if ! locale -a | grep -ix 'ja_JP.utf8' >/dev/null; then
    echo '日本語ロケールがありません。'
    result=1
fi
if (( result )); then
    echo 'Aurora を終了して Termux のリポジトリで bash install.sh を再実行してください。' >&2
    exit 1
fi
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
bash -n start.sh
bash -n session.sh
bash -n dev.sh
bash -n dev-deps.sh
env -u DISPLAY python3 -B - "${1:-/usr/share}" <<'PY'
import sys
import tkinter
from xscreen import Screen
import xml.etree.ElementTree as ET
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Wnck", "3.0")
from gi.repository import Gtk, Wnck
from model import SEARCH_APPS
from ui import tile
from pathlib import Path
share = Path(sys.argv[1])
for source in Path(".").glob("*.py"):
    compile(source.read_bytes(), str(source), "exec")
ET.parse("openbox.xml")
for item in SEARCH_APPS:
    tile(item.icon, 48)
for style in ("shell.css", share / "themes/Aurora/gtk-3.0/gtk.css"):
    Gtk.CssProvider().load_from_data(b"\n".join(line for line in Path(style).read_bytes().splitlines() if not line.startswith(b"@import")))
for path in ("start.html", "links.html", "cast.py", "cluster.py", "cluster_client.py", "cluster_compare.py",
             "prompt_client.py", "qwen.py", "qwen_client.py", "draw.py", "draw_client.py", "world.py", "world_state.py", "icons/world.svg", "netcheck.py",
             "piyo-band-player", "icons/piyoband.svg",
             "firefox_probe.py", share / "themes/Aurora/openbox-3/themerc",
             share / "themes/Aurora/xfwm4/themerc", share / "icons/Aurora/index.theme"):
    if not Path(path).is_file():
        raise SystemExit(f"{path} が見つかりません。")
print("Debian   日本語ロケール、GTK、ウインドウ管理、テーマ、アプリのインストールを確認しました。")
PY

# Query the same socket as Firefox from inside Debian. Never autospawn a
# daemon or display the socket path, cookies, stream names or client metadata.
if [[ ${PULSE_SERVER:-} == unix:/tmp/.X11-unix/au.????????/native ]]; then
    if sinks=$(LC_ALL=C timeout -k 1s 3s pactl list short sinks 2>/dev/null) &&
            grep -F $'\taurora\t' <<<"$sinks" >/dev/null; then
        case $sinks in
            *module-aaudio-sink*) driver=AAudio ;;
            *module-sles-sink*) driver='OpenSL ES' ;;
            *) driver=PulseAudio ;;
        esac
        case $sinks in
            *RUNNING*) echo "音声出力  $driver に接続済みです。再生中です。" ;;
            *) echo "音声出力  $driver に接続済みです。待機中です。" ;;
        esac
    else
        echo 'Debian から音声出力に接続できません。作業を保存し Aurora からログアウトして、再起動してください。' >&2
        result=1
    fi
fi

# Probe the running display without logging document titles, PIDs or other apps.
if [[ -n ${DISPLAY:-} ]]; then
    if ! windows=$(timeout -k 1s 6s xwininfo -root -tree 2>/dev/null); then
        echo 'X11 に接続できません。起動中の Termux:X11 を確認してください。' >&2
        exit 1
    fi
    dims=$(LC_ALL=C timeout -k 1s 3s xwininfo -root | awk '/Width:/ {w=$2} /Height:/ {print w " × " $2}') || dims=
    if [[ -n $dims ]]; then echo "X11 の現在の画面サイズは $dims です。"; fi
    # A window ID can be reused after the WM exits. Check the EWMH
    # self-reference before trusting any name on the new window.
    if owner=$(timeout -k 1s 3s xprop -root _NET_SUPPORTING_WM_CHECK 2>/dev/null) &&
            [[ $owner =~ (0x[[:xdigit:]]+)$ ]] &&
            wm_id=${BASH_REMATCH[1]} &&
            self=$(timeout -k 1s 3s xprop -id "$wm_id" _NET_SUPPORTING_WM_CHECK 2>/dev/null) &&
            [[ $self == "$owner" ]] &&
            name=$(timeout -k 1s 3s xprop -id "$wm_id" _NET_WM_NAME 2>/dev/null); then
        case ${name,,} in
            *openbox*) echo 'Openbox が動作中です。セーフモードです。' ;;
            *xfwm*) echo 'Xfwm が動作中です。通常モードです。' ;;
            *) echo 'X11 にウインドウマネージャーが登録されています。' ;;
        esac
    else
        echo 'ウインドウマネージャーを確認できません。起動したタブの [2/4] 以降のログを確認してください。' >&2
        result=1
    fi
    if [[ $windows == *'"Aurora bar"'* && $windows == *'"Aurora dock"'* ]]; then
        echo 'X11 にメニューバーと Dock があります。黒い画面ならログアウト後に aurora --legacy --lite を試してください。'
    else
        echo 'X11 に接続できましたが、メニューバーと Dock は揃っていません。Termux を手前に出しても [3/4] で止まるなら、終了後に aurora --safe を試してください。' >&2
        exit 1
    fi
fi
exit "$result"
