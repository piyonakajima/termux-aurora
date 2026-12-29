#!/bin/bash
# Runs in a fresh Debian test container with a virtual X display.
set -euo pipefail
export DISPLAY=:91
geometry=1440x960
if [[ ${1:-} == small ]]; then
    export DISPLAY=:92 AURORA_LITE=1
    geometry=420x860
elif [[ ${1:-} == safe ]]; then
    export DISPLAY=:93 AURORA_SAFE=1
    geometry=1280x800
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
if [[ ${AURORA_SAFE:-0} == 1 ]]; then
    # No Xfce session or GTK application should be required for this path.
    wm=$(xprop -root _NET_SUPPORTING_WM_CHECK | awk '{print $NF}')
    xprop -id "$wm" _NET_WM_NAME | grep -i openbox
    scrot -o .screens/safe.png
    xdotool getwindowgeometry --shell "$(wait_window '^Aurora dock$')"
    # Keep the session running across a fold and an unfold.
    geometry_check() {
        local want=$1 win=$2 width
        for _ in {1..50}; do
            width=$(xdotool getwindowgeometry --shell "$win" | sed -n 's/^WIDTH=//p')
            if [[ $width == "$want" ]]; then return; fi
            sleep .15
        done
        echo "Width $width, expected $want" >&2
        return 1
    }
    bar=$(wait_window '^Aurora bar$')
    desktop=$(wait_window '^Aurora desktop$')
    xrandr --fb 662x800 --output screen --off
    geometry_check 662 "$bar"
    geometry_check 662 "$desktop"
    xrandr --fb 1280x800 --output screen --mode 1280x800
    geometry_check 1280 "$bar"
    geometry_check 1280 "$desktop"
    sleep .6
    xdotool mousemove 23 17 click 1
    wait_window '^Aurora Menu$'
    xdotool mousemove 130 198
    sleep .35
    scrot -o .screens/menu.png
    xdotool mousemove 120 298 click 1
    wait_window '^Aurora Status$'
    sleep .6
    xdotool mousemove 412 744 click 1
    wait_window '^Aurora Search$'
    sleep .3
    xdotool type terminal
    sleep .25
    xdotool key Return
    timeout 15 xdotool search --sync --onlyvisible --class '^XTerm$'
    sleep .5
    scrot -o .screens/safe-terminal.png
    # Tap the browser with the menu open. Neither the menu nor a grab may swallow it.
    xdotool mousemove 23 17 click 1
    wait_window '^Aurora Menu$'
    xdotool mousemove 486 744 click 1
    wait_window 'Aurora Start.*Firefox|Firefox.*Aurora Start'
    sleep 1
    scrot -o .screens/firefox.png
    xdotool mousemove 486 744 click 3
    sleep 2
    xwininfo -root -tree | grep -iE 'links|firefox'
    wait_window 'Links .*Aurora Start'
    scrot -o .screens/links.png
    xdotool mousemove 486 744 click 1
    sleep .5
    xdotool getactivewindow getwindowname | grep 'Aurora Start.*Firefox'
    kill -0 "$pid"
    if grep -Eq 'Traceback|画像を読み込めません|Exception in Tkinter' .screens/"$geometry".log; then exit 1; fi
    exit 0
fi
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
