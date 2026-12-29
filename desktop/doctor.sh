#!/bin/bash
set -euo pipefail
for cmd in dbus-run-session xprop xrdb xdpyinfo xwininfo xfsettingsd xfwm4 xfconf-query xfce4-terminal openbox xterm links2 \
    thunar mousepad firefox-esr ristretto xfce4-settings-manager; do
    command -v "$cmd" >/dev/null || { echo "$cmd が見つかりません。"; exit 1; }
done
locale -a | grep -ix 'ja_JP.utf8' >/dev/null
cd /opt/aurora
env -u DISPLAY python3 - <<'PY'
import tkinter
from xscreen import Screen
import xml.etree.ElementTree as ET
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Wnck", "3.0")
from gi.repository import Gtk, Wnck
from model import APPS
from ui import tile
from pathlib import Path
ET.parse("openbox.xml")
for item in APPS:
    tile(item.icon, 48)
for style in ("shell.css", "/usr/share/themes/Aurora/gtk-3.0/gtk.css"):
    Gtk.CssProvider().load_from_data(b"\n".join(line for line in Path(style).read_bytes().splitlines() if not line.startswith(b"@import")))
for path in ("start.html", "/usr/share/themes/Aurora/openbox-3/themerc",
             "/usr/share/themes/Aurora/xfwm4/themerc", "/usr/share/icons/Aurora/index.theme"):
    if not Path(path).is_file():
        raise SystemExit(f"{path} が見つかりません。")
print("Debian   日本語ロケール、GTK、ウインドウ管理、テーマ、アプリのインストールを確認しました。")
PY

# Probe the running display without logging document titles, PIDs or other apps.
if [[ -n ${DISPLAY:-} ]]; then
    if ! windows=$(timeout -k 1s 6s xwininfo -root -tree 2>/dev/null); then
        echo 'X11 に接続できません。起動中の Termux:X11 を確認してください。' >&2
        exit 1
    fi
    dims=$(LC_ALL=C timeout -k 1s 3s xwininfo -root | awk '/Width:/ {w=$2} /Height:/ {print w " × " $2}') || dims=
    if [[ -n $dims ]]; then echo "X11 の現在の画面サイズは $dims です。"; fi
    if timeout -k 1s 3s xprop -root _NET_SUPPORTING_WM_CHECK 2>/dev/null | grep -q '0x'; then
        echo 'X11 にウインドウマネージャーが登録されています。'
    else
        echo 'X11 にウインドウマネージャーの登録を確認できません。'
    fi
    if [[ $windows == *'"Aurora bar"'* && $windows == *'"Aurora dock"'* ]]; then
        echo 'X11 にメニューバーと Dock があります。黒い画面ならログアウト後に aurora --legacy --lite を試してください。'
    else
        echo 'X11 に接続できましたが、メニューバーと Dock は揃っていません。Termux を手前に出しても [3/4] で止まるなら、終了後に aurora --safe を試してください。' >&2
        exit 1
    fi
fi
