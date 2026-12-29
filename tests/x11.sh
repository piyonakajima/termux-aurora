#!/bin/bash
# Runs in a fresh Debian test container with a virtual X display.
set -euo pipefail
export DISPLAY=:91
cd "$HOME"
mkdir -p "$HOME/screens"
Xvfb "$DISPLAY" -screen 0 1440x960x24 -nolisten tcp -noreset &
xpid=$!
trap 'kill "$xpid" 2>/dev/null || :' EXIT
for _ in {1..50}; do xdpyinfo &>/dev/null && break; sleep .1; done
bash /opt/aurora/start.sh >screens/session.log 2>&1 &
pid=$!
trap 'cat screens/session.log; kill "$pid" "$xpid" 2>/dev/null || :' EXIT
wait_window() {
    timeout 25 xdotool search --sync --onlyvisible --name "$1" | head -1
}
wait_window '^Aurora bar$'
wait_window '^Aurora dock$'
sleep .8
xprop -root _NET_WORKAREA
xdotool mousemove 417 902 click 1
wait_window 'aurora.*Thunar|^aurora$'
sleep .8
scrot -o screens/desktop.png
xdotool mousemove 1215 17
# Use the keyboard shortcut and verify it opens the real application picker.
xdotool key ctrl+alt+space
wait_window '^Aurora Search$'
xdotool type terminal
sleep .6
scrot -o screens/search.png
xdotool key Return
timeout 15 xdotool search --sync --onlyvisible --class 'xfce4-terminal'
sleep .5
scrot -o screens/terminal.png
kill -0 "$pid"
! grep -q 'Traceback (most recent call last)' screens/session.log
