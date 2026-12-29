#!/bin/bash
set -euo pipefail
: "${DISPLAY:?Termux の aurora コマンドから起動してください。}"
export LANG=ja_JP.UTF-8 LC_ALL=ja_JP.UTF-8 TZ=Asia/Tokyo
export XDG_CURRENT_DESKTOP=XFCE XDG_SESSION_TYPE=x11 GDK_BACKEND=x11
export XDG_CONFIG_HOME="$HOME/.config" XDG_CACHE_HOME="$HOME/.cache"
export XDG_DATA_HOME="$HOME/.local/share"
export PATH="$PATH:$HOME/.local/bin"
export NO_AT_BRIDGE=1 GIO_USE_VOLUME_MONITOR=unix
# Older Termux PRoot-Distro builds lack the Firefox shared-memory workaround
# added by upstream in 5.10.3. Keep the browser content sandbox enabled.
export MOZ_SHM_NO_SEALS=1
unset DBUS_SESSION_BUS_ADDRESS SESSION_MANAGER MOZ_FAKE_NO_SANDBOX MOZ_DISABLE_CONTENT_SANDBOX
cd "$HOME"
echo "[1/4] X11 ($DISPLAY) に接続します。"
timeout -k 2s 12s xdpyinfo >/dev/null || { echo "X11 $DISPLAY に接続できません。" >&2; exit 1; }
mkdir -p "$XDG_CACHE_HOME" "$XDG_DATA_HOME" "$XDG_CONFIG_HOME"
# A private runtime directory per login also avoids stale D-Bus sockets after a crash.
XDG_RUNTIME_DIR=$(mktemp -d /tmp/aurora-session.XXXXXXXX)
export XDG_RUNTIME_DIR
trap 'rm -rf -- "$XDG_RUNTIME_DIR"' EXIT
python3 /opt/aurora/defaults.py
if [[ ${AURORA_SAFE:-0} != 1 ]]; then
    status=0
    dbus-run-session -- /bin/bash /opt/aurora/session.sh || status=$?
    # Only a startup failure explicitly marked by session.sh requests a
    # retry. Logout, Ctrl+C and other errors must never restart the desktop.
    if (( status != 75 )); then exit "$status"; fi
    echo 'このままセーフモードに切り替えます。次回の起動設定は変わりません。' >&2
fi
# Reuse the display and DPI, outside the previous private session bus.
export AURORA_SAFE=1 XDG_CURRENT_DESKTOP=Openbox GTK_THEME=Aurora
/bin/bash /opt/aurora/session.sh
