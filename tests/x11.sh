#!/bin/bash
# Runs in a fresh Debian test container with a virtual X display.
set -euo pipefail
export DISPLAY=:91
geometry=1440x960
if [[ ${1:-} == small ]]; then
    export DISPLAY=:92 AURORA_LITE=1
    geometry=420x860
fi
cd "$HOME"
mkdir -p "$HOME/.screens"
Xvfb "$DISPLAY" -screen 0 "${geometry}x24" -nolisten tcp -noreset &
xpid=$!
trap 'kill "$xpid" 2>/dev/null || :' EXIT
for _ in {1..50}; do xdpyinfo &>/dev/null && break; sleep .1; done
bash /opt/aurora/start.sh >.screens/"$geometry".log 2>&1 &
pid=$!
trap 'cat .screens/"$geometry".log; kill "$pid" "$xpid" 2>/dev/null || :' EXIT
wait_window() {
    timeout 25 xdotool search --sync --onlyvisible --name "$1" | head -1
}
wait_window '^Aurora bar$'
wait_window '^Aurora dock$'
sleep .8
bash /opt/aurora/doctor.sh
grep -F '[4/4]' .screens/"$geometry".log
xprop -root _NET_WORKAREA
xprop -id "$(wait_window '^Aurora bar$')" _NET_WM_STRUT_PARTIAL
xprop -id "$(wait_window '^Aurora dock$')" _NET_WM_STRUT_PARTIAL
if [[ $geometry == 420x860 ]]; then
    scrot -o .screens/compact.png
    xdotool getwindowgeometry --shell "$(wait_window '^Aurora dock$')"
    width=$(xdotool getwindowgeometry --shell "$(wait_window '^Aurora dock$')" | sed -n 's/^WIDTH=//p')
    (( width <= 420 ))
    ! grep -q 'Traceback (most recent call last)' .screens/"$geometry".log
    exit
fi
scrot -o .screens/empty.png
xdotool mousemove 417 902 click 1
wait_window 'aurora.*Thunar|^aurora$'
sleep .8
scrot -o .screens/desktop.png
xdotool mousemove 1215 17
# Use the keyboard shortcut and verify it opens the real application picker.
xdotool key ctrl+alt+space
wait_window '^Aurora Search$'
xdotool type terminal
sleep .6
scrot -o .screens/search.png
xdotool key Return
timeout 15 xdotool search --sync --onlyvisible --class 'xfce4-terminal'
sleep .5
scrot -o .screens/terminal.png
xdotool key alt+F10
sleep .5
scrot -o .screens/maximized.png
xdotool getactivewindow getwindowgeometry --shell
xprop -root _NET_WORKAREA | grep -F '0, 34, 1440, 824'
kill -0 "$pid"
! grep -q 'Traceback (most recent call last)' .screens/"$geometry".log
