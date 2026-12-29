#!/bin/bash
# Runs inside the disposable ARM64 smoke container as the unprivileged user.
set -euo pipefail
cd "$HOME"
mkdir -p .screens
openbox --sm-disable &
wm=$!
trap 'kill "$wm" 2>/dev/null || :' EXIT
export AURORA_YOUTUBE_COMPAT=1 AURORA_DPI=144
dpkg-query -W firefox-esr
# Test the installed CLI's browser launch path. Replace the destination
# before opening the window, so no video or page is requested from YouTube.
cat >launch.py <<'PY'
from types import SimpleNamespace
import sys
sys.path.insert(0, "/src/desktop")
import browser

assert browser.YOUTUBE_HOME == "https://www.youtube.com/"
browser.YOUTUBE_HOME = browser.START
shell = SimpleNamespace(width=1080, height=1400, notice=print)
manager = browser.Browsers(shell, after=lambda *_: None)
manager.open(manager.YOUTUBE)
sys.exit(manager.processes[manager.YOUTUBE].wait())
PY
"${TEST_PROOT:-/usr/local/bin/proot}" -r / -w "$HOME" python3 -u launch.py &
player=$!
trap 'kill "$wm" "$player" 2>/dev/null || :' EXIT
win=$(timeout 65s xdotool search --sync --onlyvisible --name 'Aurora Start.*Firefox|Firefox.*Aurora Start' | head -n1)
grep -Fq '"javascript.options.ion", false' .config/aurora/firefox-youtube-compat/user.js
grep -Fq '"gfx.e10s.font-list.shared", false' .config/aurora/firefox-youtube-compat/user.js
xdotool windowactivate --sync "$win"
python3 /src/tests/page.py
xdotool key ctrl+shift+q
