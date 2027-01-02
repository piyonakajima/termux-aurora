#!/bin/bash
# Run under tests/sound.sh using its private PulseAudio null sink.
set -euo pipefail
cd "$HOME"
export DISPLAY=:105 AURORA_LITE=1 GDK_BACKEND=x11 GDK_GL=disable NO_AT_BRIDGE=1
export LC_ALL=ja_JP.UTF-8 GIO_USE_VOLUME_MONITOR=unix
[[ -x /opt/aurora/piyo-band-player && -n ${PULSE_SERVER:-} ]]
timeout 5 pactl list short sinks | grep -F $'\taurora\tmodule-null-sink'
mkdir -p .screens
log=.screens/piyo.log
tmp=$(mktemp -d)
cleanup() {
    if (( $? )); then
        cat "$log" || :
        xwininfo -root -tree || :
        scrot -o .screens/piyo-failure.png || :
    fi
    for pid in "${rec:-}" "${player:-}" "${desktop:-}" "${xvfb:-}"; do
        if [[ -n $pid ]]; then kill "$pid" 2>/dev/null || :; fi
    done
    rm -rf -- "$tmp"
}
trap cleanup EXIT
Xvfb "$DISPLAY" -screen 0 1440x960x24 -nolisten tcp -noreset >"$log" 2>&1 &
xvfb=$!
timeout 10 bash -c 'until xdpyinfo &>/dev/null; do kill -0 "$1" || exit 1; sleep .1; done' _ "$xvfb"
bash /opt/aurora/start.sh >>"$log" 2>&1 &
desktop=$!
visible() {
    local windows deadline=$((SECONDS + 25))
    while (( SECONDS < deadline )); do
        if windows=$(xdotool search --onlyvisible "$@" 2>/dev/null) && [[ -n $windows ]]; then
            printf '%s\n' "${windows%%$'\n'*}"
            return 0
        fi
        sleep .1
    done
    echo "Missing visible window: $*" >&2
    return 1
}
player_window() {
    local win
    win=$(visible --class '^PiyoBandPlayer$') || return 1
    xdotool getwindowname "$win" | grep -Fx 'Piyo Band Player' >&2 || return 1
    printf '%s\n' "$win"
}
wait_closed() {
    for _ in {1..50}; do
        if ! xdotool search --onlyvisible --name "$1" &>/dev/null; then return 0; fi
        sleep .1
    done
    echo "Window still visible: $1" >&2
    return 1
}

# Click the player in the live Dock, then open the real GTK file chooser.
dock=$(visible --name '^Aurora dock$')
sleep .6
eval "$(xdotool getwindowgeometry --shell "$dock")"
center=$(PYTHONPATH=/opt/aurora python3 -B - "$WIDTH" <<'PY'
import sys
from model import APPS, BY_ICON
cell = (int(sys.argv[1]) - 32) // len(APPS)
print(10 + APPS.index(BY_ICON["piyoband"]) * cell + cell // 2)
PY
)
xdotool mousemove --window "$dock" "$center" "$((HEIGHT / 2))" click 1
win=$(player_window)
timeout 5 xdotool windowactivate --sync "$win"
sleep .4
scrot -o .screens/piyo-dock.png
xdotool key ctrl+o
chooser=$(visible --name '^Open MIDI$')
timeout 5 xdotool windowactivate --sync "$chooser"
xdotool key Escape
wait_closed '^Open MIDI$'
timeout 5 xdotool windowactivate --sync "$win"
xdotool key ctrl+w
wait_closed '^Piyo Band Player$'

# Exercise file-manager launch with a single temporary piano note.
midi="$tmp/試奏 1.mid"
python3 - "$midi" <<'PY'
from pathlib import Path
import sys
events = bytes.fromhex("00 92 3c 70 8f 00 82 3c 00 00 ff 2f 00")
header = bytes.fromhex("4d546864 00000006 0000 0001 01e0")
Path(sys.argv[1]).write_bytes(header + b"MTrk" + len(events).to_bytes(4, "big") + events)
PY
parec --raw --device=aurora.monitor --format=s16le --rate=44100 --channels=2 \
    --latency-msec=50 >"$tmp/out.raw" 2>>"$log" &
rec=$!
# Wait for the capture stream before sending the single test note.
timeout 8 bash -c 'until pactl list short source-outputs | grep -q .; do kill -0 "$1" || exit 1; sleep .1; done' _ "$rec"
dbus-run-session -- /opt/aurora/piyo-band-player "$midi" >>"$log" 2>&1 &
player=$!
win=$(player_window)
timeout 5 xdotool windowactivate --sync "$win"
python3 - "$tmp/out.raw" <<'PY'
import gi, subprocess, sys, time
from pathlib import Path
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf
# A mapped window can still be blank until the first GTK timer fires.
for _ in range(15):
    time.sleep(.2)
    subprocess.run(["scrot", "-o", ".screens/piyo-player.png"], timeout=5, check=True)
    screen = GdkPixbuf.Pixbuf.new_from_file(".screens/piyo-player.png")
    rgb = bytes.fromhex("ffce61ff")[:screen.get_n_channels()]
    if screen.get_pixels().count(rgb * 20) > 30:
        break
else:
    raise SystemExit("Player controls did not render")
# Detect sustained output in several 50 ms blocks, excluding clicks or dither.
for _ in range(50):
    pcm = Path(sys.argv[1]).read_bytes()
    samples = memoryview(pcm[:len(pcm)//2*2]).cast("h")
    if sum(max(samples[i:i+4410]) > 128 for i in range(0, len(samples), 4410)) >= 3:
        break
    time.sleep(.1)
else:
    raise SystemExit("No sustained VST3 output on the Aurora monitor")
PY
xdotool key ctrl+w
for _ in {1..50}; do kill -0 "$player" 2>/dev/null || break; sleep .1; done
if kill -0 "$player" 2>/dev/null; then exit 1; fi
wait "$player"
player=
if grep -Eq 'Traceback|Gtk-CRITICAL|GLib-CRITICAL' "$log"; then exit 1; fi
echo 'Piyo Band Player Dock launch, chooser, MIDI file, GTK rendering and PulseAudio output passed.'
