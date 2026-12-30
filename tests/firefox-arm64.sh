#!/bin/bash
# Runs inside the disposable ARM64 smoke container as the unprivileged user.
set -euo pipefail
# Each trace mode needs its own browser lock, cache and session history.
# The disposable test container owns these directories until it exits.
HOME=$(mktemp -d)
export HOME
cd "$HOME"
mkdir -p .screens
openbox --sm-disable &
wm=$!
trap 'kill "$wm" 2>/dev/null || :' EXIT
export AURORA_YOUTUBE_COMPAT=1 AURORA_DPI=144
dpkg-query -W firefox-esr
# Test the installed CLI's browser launch path. Always start with a local page.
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
args=(-r / -w "$HOME")
if [[ -n ${TEST_RESTRICTED:-} ]]; then
    export PROOT_L2S_DIR="$TEST_RESTRICTED/links"
    if [[ $TEST_TRACE == full ]]; then export PROOT_NO_SECCOMP=1; fi
    args+=(--kill-on-exit --link2symlink -L --change-id="$(id -u):$(id -g)"
           --bind="$TEST_RESTRICTED/shm:/dev/shm"
           "$TEST_RESTRICTED/blocked_void" --trap "$TEST_RESTRICTED/blocked_statx" --trap)
    if [[ $TEST_TRACE == full ]]; then
        args+=("$TEST_RESTRICTED/blocked_set_robust_list" --trap
               "$TEST_RESTRICTED/blocked_rseq" --trap)
    fi
fi

# The two benchmark sessions use independent fresh profiles, one at a time
# on the same display. A trapped guest needs only the ordinary fast launch.
run_browser() (
    HOME=$(mktemp -d)
    ion=true
    if [[ $1 == classic ]]; then
        export AURORA_FIREFOX_SPEED=0
        ion=false
    else
        unset AURORA_FIREFOX_SPEED
    fi
    "${TEST_PROOT:-/usr/local/bin/proot}" "${args[@]}" python3 -u launch.py &
    player=$!
    trap 'kill "$player" 2>/dev/null || :' EXIT
    win=$(timeout 65s xdotool search --sync --onlyvisible --name 'Aurora Start.*Firefox|Firefox.*Aurora Start' | head -n1)
    prefs=$HOME/.config/aurora/firefox-youtube-compat/user.js
    grep -Fq "\"javascript.options.ion\", $ion" "$prefs"
    grep -Fq '"gfx.e10s.font-list.shared", false' "$prefs"
    xdotool windowactivate --sync "$win"
    python3 /src/tests/page.py "$1"
    # Optional, anonymous homepage check in the disposable ARM64 runner only.
    # Never click a video, accept a consent dialog or sign in. A remote site
    # response is informational and cannot replace the local rendering tests.
    if [[ ${TEST_YOUTUBE:-} == 1 && ${TEST_TRACE:-} == full ]]; then
        xdotool key ctrl+l
        xdotool type --delay 35 'https://www.youtube.com/'
        xdotool key Return
        if timeout 35s xdotool search --sync --onlyvisible --name '^YouTube .*Firefox$' >/dev/null &&
                sleep 6 && xdotool getwindowname "$win" | grep -q '^YouTube .*Firefox$'; then
            echo 'YouTube homepage title observed in Firefox through full PRoot tracing.'
        else
            echo 'YouTube homepage title not confirmed.'
        fi
    fi
    # Return from the test page to the start page before closing Firefox.
    xdotool key --clearmodifiers ctrl+w
    timeout 15s xdotool search --sync --onlyvisible --name 'Aurora Start.*Firefox|Firefox.*Aurora Start' >/dev/null
    # A fresh ESR profile can also open a first-run tab. Only send a close
    # key to this disposable browser while it still owns the active window.
    for tab in 1 2 3; do
        sleep .45
        [[ $(xdotool getactivewindow 2>/dev/null || :) == "$win" ]] || break
        xdotool key --clearmodifiers ctrl+w
    done
    # A PRoot tree may retain background processes after the window closes.
    # Bound teardown separately from the checks above. The EXIT trap reaps
    # this session's test wrapper without involving another Firefox session.
    for ((attempt=0; attempt<30; attempt++)); do
        if ! kill -0 "$player" 2>/dev/null; then
            wait "$player"
            trap - EXIT
            echo "Firefox exited normally."
            exit 0
        fi
        sleep 0.2
    done
    if xdotool getwindowname "$win" >/dev/null 2>&1; then
        echo 'Test Firefox window was still open at cleanup.'
        exit 1
    else
        echo 'Test Firefox window closed. Stopping the remaining PRoot test session.'
    fi
)

if [[ -z ${TEST_RESTRICTED:-} ]]; then
    run_browser classic
    run_browser fast
else
    run_browser smoke
fi
