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
    export AURORA_CAST="$HOME/test-cast"
    mkfifo "$AURORA_CAST"
    exec 6<>"$AURORA_CAST"
    geometry=1280x800
elif [[ ${1:-} == draw ]]; then
    export DISPLAY=:104 AURORA_LITE=1 AURORA_OPEN_DRAW=1 AURORA_DRAW="$HOME/test-draw"
    mkdir -m 700 "$AURORA_DRAW"
    mkfifo -m 600 "$AURORA_DRAW"/{draw-in,draw-out}
    exec 5<>"$AURORA_DRAW/draw-in"
    exec 6<>"$AURORA_DRAW/draw-out"
elif [[ ${1:-} == qwen ]]; then
    export DISPLAY=:103 AURORA_LITE=1 AURORA_OPEN_QWEN=1 AURORA_QWEN="$HOME/test-qwen"
    mkdir -m 700 "$AURORA_QWEN"
    mkfifo -m 600 "$AURORA_QWEN"/{qwen-in,qwen-out}
    exec 5<>"$AURORA_QWEN/qwen-in"
    exec 6<>"$AURORA_QWEN/qwen-out"
elif [[ ${1:-} == cluster ]]; then
    export DISPLAY=:102 AURORA_LITE=1 AURORA_OPEN_CLUSTER=1 AURORA_CLUSTER="$HOME/test-cluster"
    mkdir -m 700 "$AURORA_CLUSTER"
    mkfifo -m 600 "$AURORA_CLUSTER"/{request,reply}
    exec 5<>"$AURORA_CLUSTER/request"
    exec 6<>"$AURORA_CLUSTER/reply"
elif [[ ${1:-} == dev ]]; then
    export DISPLAY=:99 AURORA_SAFE=1 AURORA_DPI=144 AURORA_OPEN_DEV=1 AURORA_FIREFOX_COMPAT=1
    geometry=1190x1540
    # Inert CLI and a private FIFO exercise the sign-in UI without credentials.
    export AURORA_CAST="$HOME/test-device"
    mkfifo "$AURORA_CAST"
    exec 8<>"$AURORA_CAST"
    mkdir -p "$HOME/.local/bin"
    export PATH="$HOME/.local/bin:$PATH"
    [[ ! -e "$HOME/.local/bin/codex" && ! -e "$HOME/.local/bin/claude" && ! -e "$HOME/.local/bin/firefox-esr" ]]
    cat >"$HOME/.local/bin/codex" <<'MOCK'
#!/bin/bash
case "$*" in
    'login status')
        if [[ -f $HOME/test-signed-in ]]; then touch "$HOME/status-seen"; echo 'Logged in'; exit 0; fi
        echo 'Not logged in' >&2; exit 1 ;;
    'app-server --listen stdio://') exec "$HOME/test-login.py" ;;
    'login --device-auth')
        echo 'Device login test only. No account is connected.'
        touch "$HOME/started-device"
        for _ in {1..160}; do [[ ! -f $HOME/test-signed-in ]] || exit 0; sleep .1; done
        exit 1 ;;
    '--no-daemon') echo 'Codex'; touch "$HOME/started-codex"; exec sleep 60 ;;
    '--no-daemon --sandbox read-only') echo 'Review'; touch "$HOME/started-review"; exec sleep 60 ;;
    *) exit 2 ;;
esac
MOCK
    # The fake server and Firefox adapter share a synthetic URL. Only a
    # loopback address ever reaches the actual ESR binary.
    cat >"$HOME/test-login.py" <<'PY'
#!/usr/bin/python3 -I
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json, os, shutil, sys
from pathlib import Path

home = Path.home()
login = "10000000-0000-4000-8000-000000000001"
url = ("https://auth.openai.com/oauth/authorize?"
       "redirect_uri=http%3A%2F%2F127.0.0.1%3A1455%2Fauth%2Fcallback&state=example&code_challenge=mock")
port = home / "test-login-port"
if Path(sys.argv[0]).name == "firefox-esr":
    args = sys.argv[1:]
    profile = Path(args[args.index("--profile") + 1])
    assert '"gfx.e10s.font-list.shared", false' in (profile / "user.js").read_text()
    assert not any(name in os.environ for name in ("AURORA_ANDROID", "AURORA_CAST"))
    if args[-2:] == ["--private-window", "https://auth.openai.com/codex/device"]:
        (home / "device-browser").touch()
        os.execl("/bin/sleep", "sleep", "30")
    assert args[-2:] == ["--private-window", url]
    if not (home / "use-browser").exists():
        (home / "first-browser").touch()
        os.execl("/bin/sleep", "sleep", "30")
    args[-1] = f"http://127.0.0.1:{int(port.read_text())}/"
    os.execv("/usr/bin/firefox-esr", ["firefox-esr", *args])

class Callback(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        if self.path == "/":
            self.wfile.write(b"<title>Local login test</title><script>fetch('/complete')</script>")
        elif self.path == "/complete" and "Firefox" in self.headers.get("User-Agent", ""):
            (home / "test-signed-in").touch()
            print(json.dumps({"method": "account/login/completed",
                              "params": {"loginId": login, "success": True, "error": None}}), flush=True)

assert shutil.which("firefox-esr") == str(home / ".local/bin/firefox-esr")
with ThreadingHTTPServer(("127.0.0.1", 0), Callback) as server:
    port.write_text(str(server.server_port))
    req = json.loads(input())
    assert req["method"] == "initialize"
    print(json.dumps({"id": req["id"], "result": {"userAgent": "mock"}}), flush=True)
    assert json.loads(input())["method"] == "initialized"
    req = json.loads(input())
    assert req["method"] == "account/login/start" and req["params"]["type"] == "chatgpt"
    reply = {"type": "chatgpt", "loginId": login, "authUrl": url}
    print(json.dumps({"id": req["id"], "result": reply}), flush=True)
    server.serve_forever()
PY
    chmod +x "$HOME/.local/bin/codex" "$HOME/test-login.py"
    ln -s "$HOME/test-login.py" "$HOME/.local/bin/firefox-esr"
    ln -s /bin/false "$HOME/.local/bin/claude"
elif [[ ${1:-} == firefox ]]; then
    export DISPLAY=:101 AURORA_FIREFOX_COMPAT=1
    geometry=1280x960
elif [[ ${1:-} == youtube ]]; then
    export DISPLAY=:98 AURORA_SAFE=1 AURORA_DPI=144 AURORA_OPEN_YOUTUBE=1
    geometry=1344x896
    # Assert the requested origin but do not contact YouTube or fetch media.
    # The actual browser will navigate to our generated loopback WebM.
    stub=$(mktemp -d)
    cat >"$stub/firefox-esr" <<'SH'
#!/bin/bash
set -eu
[[ ${!#} == 'https://www.youtube.com/' ]] || exit 2
echo launch >>"$HOME/.screens/youtube-launches"
exec /usr/bin/firefox-esr "${@:1:$#-1}" file:///opt/aurora/start.html
SH
    chmod +x "$stub/firefox-esr"
    export PATH="$stub:$PATH"
elif [[ ${1:-} == fold ]]; then
    export DISPLAY=:94
    geometry=2208x2400
elif [[ ${1:-} == hidpi ]]; then
    export DISPLAY=:95 AURORA_SAFE=1 AURORA_DPI=144
    export AURORA_ANDROID="$HOME/test-android"
    mkfifo "$AURORA_ANDROID"
    exec 6<>"$AURORA_ANDROID"
    geometry=2048x1800
elif [[ ${1:-} == stalled-wm ]]; then
    export DISPLAY=:96 AURORA_LITE=1 AURORA_DPI=144
    geometry=1080x2400
    # Simulate a live Xfwm process that never registers with X11.
    stub=$(mktemp -d)
    printf '#!/bin/sh\nexec sleep 60\n' >"$stub/xfwm4"
    chmod +x "$stub/xfwm4"
    export PATH="$stub:$PATH"
elif [[ ${1:-} == stalled-panel ]]; then
    export DISPLAY=:100 AURORA_LITE=1 AURORA_DPI=144
    geometry=1080x2000
    export PYTHONPATH
    PYTHONPATH=$(mktemp -d)
    cat >"$PYTHONPATH/sitecustomize.py" <<'PY'
import signal, sys, time
if sys.argv[0] == '/opt/aurora/shell.py':
    real = signal.alarm
    signal.alarm = lambda n: real(3 if n == 25 else n)
    class Stall:
        def find_spec(self, fullname, path, target=None):
            if fullname == 'stage':
                print('Test post-GDK stall', flush=True)
                time.sleep(60)
    sys.meta_path.insert(0, Stall())
PY
elif [[ ${1:-} == stalled-gdk ]]; then
    export DISPLAY=:97 AURORA_LITE=1 AURORA_DPI=144
    geometry=1080x2208
    # Only stall the regular shell's Gdk import. Keep real Xfwm and X11.
    export PYTHONPATH
    PYTHONPATH=$(mktemp -d)
    cat >"$PYTHONPATH/sitecustomize.py" <<'PY'
import os, sys, time
if sys.argv[0] == '/opt/aurora/shell.py':
    class Stall:
        def find_spec(self, fullname, path, target=None):
            if fullname == 'gi.overrides.Gdk':
                print('Test GDK_GL=' + os.getenv('GDK_GL', ''), flush=True)
                time.sleep(60)
    sys.meta_path.insert(0, Stall())
PY
fi
cd "$HOME"
mkdir -p "$HOME/.screens"
if [[ ${AURORA_SAFE:-0} != 1 ]]; then
    export AURORA_READY_DIR
    AURORA_READY_DIR=$(mktemp -d "$HOME/aurora-ready.XXXXXXXX")
fi
if [[ -z ${1:-} ]]; then
    export AURORA_TRAFFIC="$HOME/test-traffic"
    mkfifo -m 600 "$AURORA_TRAFFIC"
fi
Xvfb "$DISPLAY" -screen 0 "${geometry}x24" -nolisten tcp -noreset &
xpid=$!
trap 'kill "$xpid" 2>/dev/null || :' EXIT
for _ in {1..50}; do xdpyinfo &>/dev/null && break; sleep .1; done
bash /opt/aurora/start.sh >.screens/"$geometry".log 2>&1 &
pid=$!
trap 'cat .screens/"$geometry".log; kill "$pid" "$xpid" 2>/dev/null || :' EXIT
wait_window() {
    # Startup windows can disappear mid-search (X_GetWindowAttributes /
    # BadWindow). Repeat the query within the original deadline.
    local matches deadline=$((SECONDS + 25))
    while (( SECONDS < deadline )); do
        if matches=$(xdotool search --onlyvisible --name "$1" 2>/dev/null) && [[ -n $matches ]]; then
            printf '%s\n' "${matches%%$'\n'*}"
            return 0
        fi
        sleep .15
    done
    echo "No visible window matching $1" >&2
    return 1
}
geometry_check() {
    local want=$1 win=$2 width field=${3:-WIDTH}
    for _ in {1..50}; do
        width=$(xdotool getwindowgeometry --shell "$win" | sed -n "s/^${field}=//p")
        if [[ $width == "$want" ]]; then return; fi
        sleep .15
    done
    echo "$field $width, expected $want" >&2
    return 1
}
wait_window '^Aurora bar$'
wait_window '^Aurora dock$'
dock_click() {
    local dock WIDTH HEIGHT
    dock=$(wait_window '^Aurora dock$')
    eval "$(xdotool getwindowgeometry --shell "$dock")"
    # One-based position among the ten desktop apps, before the Trash separator.
    xdotool mousemove --window "$dock" "$((10 + (2 * $1 - 1) * (WIDTH - 32) / 20))" "$((HEIGHT / 2))" click 1
}
sleep .8
bash /opt/aurora/doctor.sh
grep -F '[4/4]' .screens/"$geometry".log
if [[ -n ${AURORA_READY_DIR:-} ]]; then
    rmdir "$AURORA_READY_DIR/ready" "$AURORA_READY_DIR"
fi
xprop -root _NET_WORKAREA
if [[ ${1:-} == draw ]]; then
    draw=$(wait_window '^Aurora Draw$')
    IFS= read -r -t 8 -u 5 line
    sid=${line%% *}
    [[ $sid =~ ^[a-f0-9]{24}$ && $line == "$sid status " ]]
    draw_request() {
        local line
        IFS= read -r -t 8 -u 5 line
        [[ $line == "$sid $1" ]] || { echo "Expected Draw $1"; exit 1; }
    }
    printf '{"session":"%s","status":"missing"}\n' "$sid" >&6
    sleep .6
    eval "$(xdotool getwindowgeometry --shell "$draw")"
    scrot -o .screens/draw-setup.png
    xdotool mousemove --window "$draw" "$((WIDTH-85))" "$((HEIGHT-38))" click 1
    draw_request 'status '
    printf '{"session":"%s","status":"ready"}\n' "$sid" >&6
    sleep .6
    xdotool mousemove --window "$draw" "$((WIDTH-85))" "$((HEIGHT-38))" click 1
    draw_request 'ask A quiet mountain lake at sunrise, pine trees, warm light, anime landscape'
    printf '{"session":"%s","status":"loading","message":"テスト用の画像を準備中…"}\n' "$sid" >&6
    # A CPU-independent test pattern exercises the actual PNG decoder and file copy.
    fixture="$AURORA_DRAW/draw-preview.png"
    python3 - "$fixture" <<'PATTERN'
from pathlib import Path
import struct, sys, zlib
def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
header = struct.pack(">IIBBBBB", 512, 512, 8, 2, 0, 0, 0)
rows = b"".join(b"\0" + bytes((48 + y // 3, 65 + y // 4, 204 - y // 8)) * 512 for y in range(512))
Path(sys.argv[1]).write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) +
                              chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))
PATTERN
    sha=$(sha256sum <"$fixture")
    name=Aurora-20270101-091552-12345678.png
    printf '{"session":"%s","status":"done","filename":"%s","sha256":"%s","elapsed":3.5,"seed":42}\n' \
        "$sid" "$name" "${sha%% *}" >&6
    sleep 1
    scrot -o .screens/draw.png
    # A saved PNG alone would not detect a failed or blank Tk preview.
    python3 - <<'PREVIEW'
import gi
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf
screen = GdkPixbuf.Pixbuf.new_from_file(".screens/draw.png")
pixels = screen.get_pixels()
colors = (bytes((48+y//3, 65+y//4, 204-y//8, 255))[:screen.get_n_channels()] for y in range(240, 265))
assert any(pixel * 256 in pixels for pixel in colors), "Draw preview is missing"
PREVIEW
    xdotool mousemove --window "$draw" "$((WIDTH-80))" 31 click 1
    for _ in {1..40}; do [[ -s $HOME/Pictures/Aurora/$name ]] && break; sleep .1; done
    cmp "$fixture" "$HOME/Pictures/Aurora/$name"
    # Exercise GPU setup retry, 256px comparison and cancellation over the
    # actual private pipes. These events are UI fixtures, not a benchmark.
    xdotool mousemove --window "$draw" "$((WIDTH*40/100))" 86 click 1
    sleep .3
    xdotool mousemove --window "$draw" "$((WIDTH-85))" "$((HEIGHT-38))" click 1
    draw_request 'status '
    printf '{"session":"%s","status":"ready","gpu":true}\n' "$sid" >&6
    sleep .5
    xdotool mousemove --window "$draw" "$((WIDTH*65/100))" 86 click 1
    xdotool mousemove --window "$draw" "$((WIDTH-85))" "$((HEIGHT-38))" click 1
    draw_request 'mini A quiet mountain lake at sunrise, pine trees, warm light, anime landscape'
    printf '{"session":"%s","status":"progress","message":"表示テスト","run":2,"runs":2,"backend":"gpu","size":256,"cpu_seconds":90,"percent":55,"eta":34}\n' "$sid" >&6
    sleep .5
    scrot -o .screens/draw-progress-fixture.png
    xdotool mousemove --window "$draw" "$((WIDTH-85))" "$((HEIGHT-38))" click 1
    draw_request 'cancel '
    printf '{"session":"%s","status":"cancelled"}\n' "$sid" >&6
    sleep .4
    xdotool key ctrl+w
    draw_request 'close '
    if grep -Eq 'Traceback|Exception in Tkinter' .screens/"$geometry".log; then exit 1; fi
    echo 'Draw setup, retry, preview and local PNG copy passed with a test pattern.'
    exit 0
fi
if [[ ${1:-} == qwen ]]; then
    qwen=$(wait_window '^Aurora Qwen$')
    IFS= read -r -t 8 -u 5 line
    sid=${line%% *}
    [[ $sid =~ ^[a-f0-9]{24}$ && $line == "$sid status " ]]
    qwen_request() {
        local line
        IFS= read -r -t 8 -u 5 line
        [[ $line == "$sid $1" ]] || { echo "Expected Qwen $1"; exit 1; }
    }
    printf '{"session":"%s","status":"missing"}\n' "$sid" >&6
    sleep .5
    eval "$(xdotool getwindowgeometry --shell "$qwen")"
    scrot -o .screens/qwen-setup.png
    xdotool mousemove --window "$qwen" "$((WIDTH-56))" "$((HEIGHT-46))" click 1
    qwen_request 'status '
    printf '{"session":"%s","status":"ready","model":"Qwen3.5-2B","backend":"CPU"}\n' "$sid" >&6
    sleep .5
    xdotool mousemove --window "$qwen" "$((WIDTH/3))" "$((HEIGHT-46))" click 1
    xdotool type --delay 40 hello
    xdotool key Return
    qwen_request 'ask hello'
    printf '{"session":"%s","status":"delta","text":"こんにちは。"}\n' "$sid" >&6
    printf '{"session":"%s","status":"delta","text":"今日はどんなお手伝いをしましょうか？"}\n' "$sid" >&6
    printf '{"session":"%s","status":"done","tokens":24,"tps":8.5}\n' "$sid" >&6
    sleep .6
    scrot -o .screens/qwen.png
    xdotool mousemove --window "$qwen" "$((WIDTH-70))" 34 click 1
    qwen_request 'clear '
    printf '{"session":"%s","status":"cleared"}\n' "$sid" >&6
    sleep .4
    xdotool key ctrl+w
    qwen_request 'close '
    if grep -Eq 'Traceback|Exception in Tkinter' .screens/"$geometry".log; then exit 1; fi
    echo 'Qwen setup, chat and clear passed with simulated model responses.'
    exit 0
fi
if [[ ${1:-} == cluster ]]; then
    cluster=$(wait_window '^Aurora Cluster$')
    cluster_request() {
        local action
        IFS= read -r -t 8 -u 5 action
        [[ $action == "$1" ]] || { echo "Expected $1, received $action"; exit 1; }
    }
    cluster_request probe
    printf '%s\n' '{"status":"ready","model":"テスト端末","gpu":"Test GPU","gl":"OpenGL ES 3.2","android":"17","ram_gb":11.5}' >&6
    sleep .8
    eval "$(xdotool getwindowgeometry --shell "$cluster")"
    xdotool mousemove --window "$cluster" "$((WIDTH/4))" "$((HEIGHT-38))" click 1
    cluster_request quick
    printf '%s\n' '{"status":"running","elapsed":3,"target":5,"gflops":121}' >&6
    sleep .6
    scrot -o .screens/cluster-running.png
    printf '%s\n' '{"status":"done","date":"2026-12-31 12:00","size":512,"samples":5,"seconds":5.01,"gflops":120.9,"peak":130.3,"first":121.4,"last":118.7}' >&6
    sleep .6
    scrot -o .screens/cluster.png
    xdotool mousemove --window "$cluster" "$((3*WIDTH/4))" "$((HEIGHT-38))" click 1
    cluster_request long
    sleep .4
    xdotool mousemove --window "$cluster" "$((WIDTH/2))" "$((HEIGHT-38))" click 1
    cluster_request cancel
    printf '%s\n' '{"status":"cancelled"}' >&6
    sleep .5
    # Pair one simulated child from the existing cluster window.
    xdotool mousemove --window "$cluster" "$((WIDTH-80))" 27 click 1
    cluster_request nodes
    printf '%s\n' '{"status":"nodes","nodes":[],"last":null}' >&6
    sleep .6
    scrot -o .screens/cluster-setup.png
    xdotool mousemove --window "$cluster" "$((WIDTH/2))" "$((HEIGHT-38))" click 1
    sleep .4
    xdotool mousemove --window "$cluster" "$((WIDTH/2))" 110 click 1
    xdotool type --delay 60 '192.168.1.8'
    xdotool key Return
    cluster_request 'pair 192.168.1.8'
    printf '%s\n' '{"status":"pairing","code":"01234567"}' >&6
    sleep .5
    printf '%s\n' '{"status":"nodes","nodes":[{"slot":1,"ip":"192.168.1.8","model":"テスト子機","gpu":"Test GPU 2","gflops":0}],"last":null}' >&6
    sleep .7
    xdotool mousemove --window "$cluster" "$((5*WIDTH/6))" "$((HEIGHT-38))" click 1
    cluster_request compare
    printf '%s\n' '{"status":"comparing","phase":"team","completed":3200,"total":6400,"elapsed":2.6}' >&6
    sleep .5
    scrot -o .screens/cluster-comparing.png
    printf '%s\n' '{"status":"compared","result":{"date":"2026-12-31 12:01","solo":8.0,"team":5.0,"speedup":1.6,"total":6400,"rows":[{"model":"テスト端末","gpu":"Test GPU","ip":"","gflops":216,"count":4000},{"model":"テスト子機","gpu":"Test GPU 2","ip":"192.168.1.8","gflops":132,"count":2400}]}}' >&6
    sleep .7
    scrot -o .screens/cluster-comparison.png
    xdotool mousemove --window "$cluster" "$((WIDTH/6))" "$((HEIGHT-38))" click 1
    sleep .4
    xdotool mousemove --window "$cluster" "$((WIDTH/4))" "$((HEIGHT-38))" click 1
    cluster_request quick
    printf '%s\n' '{"status":"cancelled"}' >&6
    if grep -Eq 'Traceback|Exception in Tkinter' .screens/"$geometry".log; then exit 1; fi
    echo 'Cluster controls passed with simulated GPU responses.'
    exit 0
fi
if [[ ${1:-} == dev ]]; then
    dev=$(wait_window '^Aurora Dev$')
    sleep .5
    eval "$(xdotool getwindowgeometry --shell "$dev")"
    dw=$WIDTH dh=$HEIGHT
    scrot -o .screens/dev.png
    # Start normal sign-in, then explicitly request the device-code fallback.
    xdotool mousemove --window "$dev" "$((dw/2))" "$((dh*148/558))" click 1
    auth=$(wait_window '^Codex Login$')
    for _ in {1..80}; do [[ ! -e $HOME/first-browser ]] || break; sleep .1; done
    [[ -e $HOME/first-browser && ! -e $HOME/started-device ]]
    eval "$(xdotool getwindowgeometry --shell "$auth")"
    scrot -o .screens/dev-browser.png
    xdotool mousemove --window "$auth" "$((WIDTH/2))" "$((HEIGHT*61/100))" click 1
    for _ in {1..60}; do [[ ! -e $HOME/started-device ]] || break; sleep .1; done
    [[ -e $HOME/started-device && ! -e $HOME/started-codex ]]
    auth=$(wait_window '^Codex Login$')
    eval "$(xdotool getwindowgeometry --shell "$auth")"
    scrot -o .screens/dev-login.png
    # Simulate a phone accepting the request without showing a browser.
    row=$((HEIGHT*87/100))
    xdotool mousemove --window "$auth" "$((WIDTH*3/4))" "$row" click 1
    IFS= read -r -t 5 -N 1 -u 8 key
    [[ $key == D ]]
    xdotool mousemove --window "$auth" "$((WIDTH/2))" "$((HEIGHT-18))" click 1
    python3 -I - <<'PY'
import tkinter as tk
root = tk.Tk()
root.withdraw()
assert root.clipboard_get() == "https://auth.openai.com/codex/device"
root.destroy()
PY
    xdotool mousemove --window "$auth" "$((WIDTH/4))" "$row" click 1
    for _ in {1..50}; do [[ ! -e $HOME/device-browser ]] || break; sleep .1; done
    [[ -e $HOME/device-browser && ! -e $HOME/status-seen ]]
    touch "$HOME/test-signed-in"
    for _ in {1..60}; do [[ ! -e $HOME/status-seen ]] || break; sleep .1; done
    [[ -e $HOME/status-seen && ! -e $HOME/started-codex ]]
    echo 'Explicit device-code fallback passed with a mock client.'
    # Sign the mock out again. Selecting a pair should now open Firefox and
    # continue automatically only once the local page executes JavaScript.
    sleep .5
    rm "$HOME/"{test-signed-in,started-device}
    touch "$HOME/use-browser"
    xdotool windowactivate --sync "$dev"
    xdotool mousemove --window "$dev" "$((dw*403/460))" "$((dh*27/558))" click 1
    sleep .6
    xdotool mousemove --window "$dev" "$((dw/2))" "$((dh*239/558))" click 1
    for _ in {1..250}; do
        [[ ! -e $HOME/started-codex || ! -e $HOME/started-review ]] || break
        sleep .1
    done
    [[ -e $HOME/test-signed-in && ! -e $HOME/started-device && -e $HOME/started-codex && -e $HOME/started-review ]]
    if grep -Fq 'code_challenge=mock' .screens/"$geometry".log; then exit 1; fi
    echo 'Firefox loaded the local sign-in page and both mock Codex tabs opened.'
    socket=$(PYTHONPATH=/opt/aurora python3 -c 'import team; print(team.server(team.project_dir(),"pair")[2])')
    tmux -L "$socket" list-windows -t pair
    terminal=$(wait_window '^Aurora Dev Codex')
    xdotool windowactivate --sync "$terminal"
    eval "$(xdotool getwindowgeometry --shell "$terminal")"
    sleep .4
    scrot -o .screens/dev-pair.png
    # The centre of the bottom status line is the Review tab. Send a real
    # pointer click through xterm; selecting it via tmux would skip mouse input.
    [[ $(tmux -L "$socket" display-message -p -t 'pair:' '#W') == Codex ]]
    xdotool mousemove --window "$terminal" "$((WIDTH/2))" "$((HEIGHT-22))" click 1
    for _ in {1..20}; do
        [[ $(tmux -L "$socket" display-message -p -t 'pair:' '#W') != Review ]] || break
        sleep .1
    done
    [[ $(tmux -L "$socket" display-message -p -t 'pair:' '#W') == Review ]]
    echo 'Switched to Review by clicking the tmux tab.'
    tmux -L "$socket" kill-server
    rm "$HOME/.local/bin/"{codex,claude,firefox-esr}
    sleep .5
    xdotool windowactivate --sync "$dev"
    eval "$(xdotool getwindowgeometry --shell "$dev")"
    xdotool mousemove --window "$dev" "$((WIDTH/4))" "$((HEIGHT*438/558))" click 1
    timeout 12 xdotool search --sync --onlyvisible --class '^AuroraDevTerminal$'
    for _ in {1..40}; do tmux has-session -t 'aurora' 2>/dev/null && break; sleep .2; done
    tmux has-session -t 'aurora'
    [[ $(tmux show-options -t 'aurora' -v mouse) == on ]]
    [[ $(tmux display-message -p -t 'aurora:' '#{pane_current_path}') == "$HOME/Projects" ]]
    tmux split-window -h -t 'aurora:'
    [[ $(tmux list-panes -t 'aurora:' | wc -l) == 2 ]]
    sleep .5
    tmux list-sessions
    scrot -o .screens/dev-tmux.png
    # Reattach using the same project button. Both panes must survive.
    tmux detach-client -s aurora
    sleep .5
    xdotool windowactivate --sync "$dev"
    xdotool mousemove --window "$dev" "$((WIDTH/4))" "$((HEIGHT*438/558))" click 1
    for _ in {1..40}; do
        if [[ $(tmux display-message -p -t aurora: '#{session_attached}') == 1 ]]; then break; fi
        sleep .2
    done
    [[ $(tmux display-message -p -t aurora: '#{session_attached}') == 1 ]]
    [[ $(tmux list-panes -t aurora: | wc -l) == 2 ]]
    tmux kill-session -t 'aurora'
    if grep -Eq 'Traceback|Exception in Tkinter' .screens/"$geometry".log; then exit 1; fi
    exit 0
fi
if [[ ${1:-} == youtube ]]; then
    pactl list short sinks | grep -F $'\taurora\t'
    player=$(wait_window 'Aurora Start.*Firefox|Firefox.*Aurora Start')
    xprop -id "$player" WM_CLASS | grep -i aurora-youtube
    test -f "$HOME/.config/aurora/firefox-youtube/user.js"
    xdotool windowminimize "$player"
    sleep .4
    scrot -o .screens/video-dock.png
    dock_click 4
    sleep .8
    [[ $(xdotool getactivewindow) == "$player" ]]
    python3 /src/tests/av.py
    [[ $(wc -l <.screens/youtube-launches) == 1 ]]
    exit 0
fi
if [[ ${1:-} == stalled-* ]]; then
    log=.screens/"$geometry".log
    if [[ $1 == stalled-wm ]]; then
        grep -F 'Xfwm の起動を確認できません' "$log"
        if grep -Fq 'GTK を読み込みます' "$log"; then exit 1; fi
    elif [[ $1 == stalled-gdk ]]; then
        grep -F 'Test GDK_GL=disable' "$log"
        grep -F 'GTK の画面接続（15 秒）' "$log"
    else
        grep -F 'Test post-GDK stall' "$log"
        grep -F 'デスクトップの準備（25 秒）' "$log"
    fi
    [[ $(grep -Fc '[4/4]' "$log") == 1 ]]
    grep -F '[4/4] セーフモード' "$log"
    xrdb -query | grep -E '^Xft.dpi:[[:space:]]+144$'
    wm=$(xprop -root _NET_SUPPORTING_WM_CHECK | awk '{print $NF}')
    xprop -id "$wm" _NET_WM_NAME | grep -i openbox
    if grep -Eq 'Traceback|Exception in Tkinter' "$log"; then exit 1; fi
    scrot -o ".screens/$1.png"
    exit 0
fi
if [[ ${AURORA_SAFE:-0} != 1 ]]; then
    grep -F '[4/4] デスクトップ' .screens/"$geometry".log
fi
if [[ ${1:-} == firefox ]]; then
    # The ordinary GTK desktop stays idle until the user taps the compass.
    if grep -Fq 'Firefox 診断' .screens/"$geometry".log; then exit 1; fi
    dock_click 3
    main=$(wait_window 'Aurora Start.*Firefox|Firefox.*Aurora Start')
    xprop -id "$main" WM_CLASS | grep -i firefox
    prefs=$HOME/.config/aurora/firefox-desktop-compat/user.js
    grep -Fq '"gfx.e10s.font-list.shared", false' "$prefs"
    grep -Fq '"javascript.options.baselinejit", true' "$prefs"
    grep -Fq '"javascript.options.ion", true' "$prefs"
    grep -F 'Firefox 診断  デスクトップ互換モード' .screens/"$geometry".log
    exit 0
fi
if [[ ${1:-} == fold ]]; then
    # Exercise native pixel densities in a single session. These are sample
    # viewports; Xvfb has no access to Android or a particular hinge sensor.
    bar=$(wait_window '^Aurora bar$')
    desktop=$(wait_window '^Aurora desktop$')
    dock=$(wait_window '^Aurora dock$')
    for size in 2208x1768 1080x2400 2208x1768; do
        xrandr --fb "$size" --output screen --off
        width=${size%x*}
        height=${size#*x}
        geometry_check "$width" "$bar"
        geometry_check "$width" "$desktop"
        geometry_check "$height" "$desktop" HEIGHT
        sleep .6
        eval "$(xdotool getwindowgeometry --shell "$dock")"
        (( X >= 0 && width - 2 * X - WIDTH >= -2 && width - 2 * X - WIDTH <= 2 ))
        (( Y + HEIGHT <= height && Y + HEIGHT >= height - 18 ))
        scrot -o .screens/fold-"$size".png
    done
    # The keyboard shrinks both the available height and, after folding,
    # width. Use a normal window without terminal character-grid size hints.
    python3 - <<'PY' &
import tkinter as tk
root = tk.Tk()
root.title("Aurora resize test")
root.geometry("1320x1120+160+160")
root.after(30000, root.destroy)
root.mainloop()
PY
    client=$!
    win=$(wait_window '^Aurora resize test$')
    geometry_check 1320 "$win"
    geometry_check 1120 "$win" HEIGHT
    xrandr --fb 1080x960 --output screen --off
    geometry_check 1080 "$bar"
    for _ in {1..40}; do
        eval "$(xdotool getwindowgeometry --shell "$win")"
        if (( WIDTH <= 1080 && HEIGHT <= 960 )); then break; fi
        sleep .15
    done
    (( WIDTH <= 1080 && HEIGHT <= 960 ))
    xrandr --fb 2208x1768 --output screen --off
    geometry_check 2208 "$bar"
    geometry_check 1320 "$win"
    geometry_check 1120 "$win" HEIGHT
    kill "$client" || :
    wait "$client" || :
    echo "Fold and keyboard window restoration passed."
    if grep -Eq 'Traceback|Gtk-CRITICAL|GLib-CRITICAL' .screens/"$geometry".log; then exit 1; fi
    exit 0
fi
if [[ ${1:-} == hidpi ]]; then
    xprop -root _NET_WORKAREA | grep -F '0, 84, 2048, 1584'
    xrdb -query | grep -E '^Xft.dpi:[[:space:]]+144$'
    xdotool getwindowgeometry --shell "$(wait_window '^Aurora bar$')" | grep -Fx 'HEIGHT=84'
    xdotool getwindowgeometry --shell "$(wait_window '^Aurora dock$')" | grep -Fx 'HEIGHT=114'
    xdotool mousemove 46 42 click 1
    wait_window '^Aurora Menu$'
    xdotool mousemove 230 1228
    sleep .5
    scrot -o .screens/hidpi.png
    xdotool click 1
    IFS= read -t 4 -r -N 1 -u 6 msg
    [[ $msg == Y ]]
    xdotool mousemove 46 42 click 1
    wait_window '^Aurora Menu$'
    xdotool mousemove 230 1140 click 1
    IFS= read -t 4 -r -N 1 -u 6 msg
    [[ $msg == C ]]
    # The compass and the top shortcut must respect --android too.
    for target in compass shortcut; do
        if [[ $target == compass ]]; then dock_click 3; else xdotool mousemove 496 42 click 1; fi
        IFS= read -t 4 -r -N 1 -u 6 msg
        [[ $msg == C ]]
    done
    xdotool mousemove 46 42 click 1
    wait_window '^Aurora Menu$'
    xdotool mousemove 230 500 click 1
    compat=$(wait_window 'Aurora Start.*Firefox|Firefox.*Aurora Start')
    sleep .8
    xprop -id "$compat" WM_CLASS | grep -i aurora-compat
    test -f "$HOME/.config/aurora/firefox-compat/user.js"
    scrot -o .screens/compat.png
    python3 /src/tests/page.py
    xdotool mousemove 46 42 click 1
    wait_window '^Aurora Menu$'
    xdotool mousemove 230 412 click 1
    regular=$(wait_window 'Aurora Start.*Firefox|Firefox.*Aurora Start')
    [[ $regular != "$compat" ]]
    xdotool mousemove 46 42 click 1
    wait_window '^Aurora Menu$'
    xdotool mousemove 230 500 click 1
    sleep .5
    [[ $(xdotool getactivewindow) == "$compat" ]]
    if grep -Eq 'Traceback|画像を読み込めません|Exception in Tkinter' .screens/"$geometry".log; then exit 1; fi
    exit 0
fi
if [[ ${AURORA_SAFE:-0} == 1 ]]; then
    # No Xfce session or GTK application should be required for this path.
    wm=$(xprop -root _NET_SUPPORTING_WM_CHECK | awk '{print $NF}')
    xprop -id "$wm" _NET_WM_NAME | grep -i openbox
    scrot -o .screens/safe.png
    xdotool mousemove 1110 17 click 1
    wait_window '^Aurora Control Center$'
    sleep .4
    scrot -o .screens/safe-controls.png
    # Use the same touch target as on the phone. Check both actions without
    # reaching an Android device. Keep evidence if the client never maps.
    xdotool mousemove 1110 350 click 1
    if ! cast_win=$(wait_window '^Aurora Cast$'); then
        xwininfo -root -tree
        scrot -o .screens/cast-failure.png
        exit 1
    fi
    xdotool windowactivate --sync "$cast_win"
    sleep .5
    scrot -o .screens/cast.png
    xdotool key Return
    IFS= read -r -t 4 -N 1 -u 6 msg
    [[ $msg == T ]]
    xdotool key Tab Return
    IFS= read -r -t 4 -N 1 -u 6 msg
    [[ $msg == G ]]
    xdotool key Escape
    sleep .25
    xdotool getwindowgeometry --shell "$(wait_window '^Aurora dock$')"
    # Keep the session running across a fold and an unfold.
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
    # The extra World row slightly compacts the main menu at 1280 × 800.
    xdotool mousemove 120 448 click 1
    wait_window '^Aurora Status
    sleep .6
    dock_click 2
    picker=$(wait_window '^Aurora Search$')
    sleep .3
    xdotool type terminal
    sleep .25
    xdotool mousemove --window "$picker" 60 220 click 1
    sleep .2
    wait_window '^Aurora Search$'
    xdotool mousemove --window "$picker" 60 76 click 1
    timeout 15 xdotool search --sync --onlyvisible --class '^XTerm$'
    sleep .5
    scrot -o .screens/safe-terminal.png
    # Tap the browser with the menu open. Neither the menu nor a grab may swallow it.
    xdotool mousemove 23 17 click 1
    wait_window '^Aurora Menu$'
    dock_click 3
    wait_window 'Aurora Start.*Firefox|Firefox.*Aurora Start'
    sleep 1
    scrot -o .screens/firefox.png
    # A tab can crash while Firefox stays open. Reach Links without right-click.
    xdotool mousemove 23 17 click 1
    wait_window '^Aurora Menu$'
    xdotool mousemove 120 286 click 1
    sleep 2
    xwininfo -root -tree | grep -iE 'links|firefox'
    wait_window 'Links .*Aurora Start Lite'
    scrot -o .screens/links.png
    python3 /src/tests/page.py links
    dock_click 3
    sleep .5
    xdotool getactivewindow getwindowname | grep 'Aurora Start.*Firefox'
    # A mapped window alone doesn't catch a crashed content process.
    # Navigate to a local HTTP origin, then check JavaScript in the new tab.
    python3 /src/tests/page.py
    # Check the menu with the bridge absent, as on an older launcher.
    xdotool mousemove 23 17 click 1
    wait_window '^Aurora Menu$'
    xdotool mousemove 120 583 click 1
    wait_window '^Aurora Cluster
    sleep .3
    scrot -o .screens/cluster-no-host.png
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
    dock_click 2
    wait_window '^Aurora Search$'
    xdotool key Page_Down
    sleep .4
    scrot -o .screens/compact-search.png
    xdotool type codex
    xdotool key Return
    wait_window '^Aurora Dev$'
    sleep .5
    scrot -o .screens/compact-dev.png
    ! grep -q 'Traceback (most recent call last)' .screens/"$geometry".log
    exit
fi
scrot -o .screens/empty.png
dock_click 1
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
# Show the controls, turn on Stage and switch to Thunar from the first card.
xdotool key alt+F9
sleep .4
xdotool mousemove 1272 17 click 1
controls=$(wait_window '^Aurora Control Center$')
sleep .5
scrot -o .screens/controls.png
eval "$(xdotool getwindowgeometry --shell "$controls")"
xdotool mousemove "$((X + WIDTH/4))" "$((Y + HEIGHT*4/5))" click 1
stage=$(wait_window '^Aurora Stage$')
sleep .6
xprop -id "$stage" _NET_WM_STRUT_PARTIAL | grep -F '128, 0, 0, 0'
xdotool mousemove 64 398 click 1
sleep .5
xdotool getactivewindow getwindowname | grep -Ei 'aurora|Thunar'
xdotool mousemove 994 798
sleep .4
scrot -o .screens/stage.png
# Left tile action from the app menu. A full-size Thunar normally spans 820 px.
xdotool mousemove 77 17 click 1
sleep .3
xdotool key Home Return
sleep .5
xdotool getactivewindow getwindowgeometry --shell
eval "$(xdotool getactivewindow getwindowgeometry --shell)"
(( WIDTH > 620 && WIDTH <= 656 ))
scrot -o .screens/tiled.png
# xdotool reports the client size. Also assert that the decorated frame
# fits above the Dock and lines up with the left and top work area edges.
PYTHONPATH=/opt/aurora python3 - "$WINDOW" <<'PYTEST'
import sys
from xscreen import Screen
screen = Screen()
window = screen.connection.create_resource_object("window", int(sys.argv[1]))
frame = screen.frame(window)
print("Left tile:", frame)
assert frame == (128, 34, 656, 824), frame
PYTEST
thunar=$WINDOW
check_tile() {
    PYTHONPATH=/opt/aurora python3 - "$thunar" "$@" <<'PYTEST'
import sys, time
from xscreen import Screen
screen = Screen()
window = screen.connection.create_resource_object("window", int(sys.argv[1]))
expected = tuple(map(int, sys.argv[2:]))
for _ in range(30):
    frame = screen.frame(window)
    if frame == expected:
        break
    time.sleep(.1)
print("Fold tile:", frame)
assert frame == expected, (frame, expected)
PYTEST
}
# Feed the live GTK bar 1.24 Mbps down and 125 kbps up. The next resize
# dismisses the notice so it cannot cover later screenshots.
if [[ -z ${1:-} ]]; then
    timeout 3 bash -c 'printf "1000 0 0\n2000 155000 15625\n" >"$AURORA_TRAFFIC"'
    rm "$AURORA_TRAFFIC"
    sleep 1.3
    xdotool mousemove 1130 17 click 1
    notice=$(wait_window '^Aurora notice$')
    sleep .2
    eval "$(xdotool getwindowgeometry --shell "$notice")"
    (( X >= 0 && X + WIDTH <= 1440 && Y >= 34 && Y + HEIGHT <= 858 ))
    scrot -o .screens/traffic.png
fi
# A cover-width viewport hides Stage while preserving a search query.
bar=$(wait_window '^Aurora bar$')
desktop=$(wait_window '^Aurora desktop$')
xdotool key ctrl+alt+space
wait_window '^Aurora Search$'
xdotool type terminal
xrandr --fb 420x860 --output screen --off
geometry_check 420 "$bar"
geometry_check 420 "$desktop"
sleep .6
if xdotool search --onlyvisible --name '^Aurora Stage$'; then exit 1; fi
# Work height is 860 - 42 - (33 + 20 + 18) = 747. The top gets 373.
check_tile 0 42 420 373
wait_window '^Aurora Search$'
scrot -o .screens/cover-search.png
xdotool key Escape
xrandr --fb 1440x960 --output screen --mode 1440x960
geometry_check 1440 "$bar"
geometry_check 1440 "$desktop"
wait_window '^Aurora Stage$'
sleep .5
check_tile 128 34 656 824
dock_click 3
wait_window 'Aurora Start.*Firefox|Firefox.*Aurora Start'
xdotool mousemove 1100 837
sleep 1
xdotool getactivewindow getwindowgeometry --shell
scrot -o .screens/gtk-browser.png
kill -0 "$pid"
if grep -Eq 'Traceback|Gtk-CRITICAL|GLib-CRITICAL' .screens/"$geometry".log; then exit 1; fi

    sleep .6
    dock_click 2
    picker=$(wait_window '^Aurora Search$')
    sleep .3
    xdotool type terminal
    sleep .25
    xdotool mousemove --window "$picker" 60 220 click 1
    sleep .2
    wait_window '^Aurora Search$'
    xdotool mousemove --window "$picker" 60 76 click 1
    timeout 15 xdotool search --sync --onlyvisible --class '^XTerm$'
    sleep .5
    scrot -o .screens/safe-terminal.png
    # Tap the browser with the menu open. Neither the menu nor a grab may swallow it.
    xdotool mousemove 23 17 click 1
    wait_window '^Aurora Menu$'
    dock_click 3
    wait_window 'Aurora Start.*Firefox|Firefox.*Aurora Start'
    sleep 1
    scrot -o .screens/firefox.png
    # A tab can crash while Firefox stays open. Reach Links without right-click.
    xdotool mousemove 23 17 click 1
    wait_window '^Aurora Menu$'
    xdotool mousemove 120 286 click 1
    sleep 2
    xwininfo -root -tree | grep -iE 'links|firefox'
    wait_window 'Links .*Aurora Start Lite'
    scrot -o .screens/links.png
    python3 /src/tests/page.py links
    dock_click 3
    sleep .5
    xdotool getactivewindow getwindowname | grep 'Aurora Start.*Firefox'
    # A mapped window alone doesn't catch a crashed content process.
    # Navigate to a local HTTP origin, then check JavaScript in the new tab.
    python3 /src/tests/page.py
    # Check the menu with the bridge absent, as on an older launcher.
    xdotool mousemove 23 17 click 1
    wait_window '^Aurora Menu$'
    xdotool mousemove 120 618 click 1
    wait_window '^Aurora Cluster$'
    sleep .3
    scrot -o .screens/cluster-no-host.png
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
    dock_click 2
    wait_window '^Aurora Search$'
    xdotool key Page_Down
    sleep .4
    scrot -o .screens/compact-search.png
    xdotool type codex
    xdotool key Return
    wait_window '^Aurora Dev$'
    sleep .5
    scrot -o .screens/compact-dev.png
    ! grep -q 'Traceback (most recent call last)' .screens/"$geometry".log
    exit
fi
scrot -o .screens/empty.png
dock_click 1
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
# Show the controls, turn on Stage and switch to Thunar from the first card.
xdotool key alt+F9
sleep .4
xdotool mousemove 1272 17 click 1
controls=$(wait_window '^Aurora Control Center$')
sleep .5
scrot -o .screens/controls.png
eval "$(xdotool getwindowgeometry --shell "$controls")"
xdotool mousemove "$((X + WIDTH/4))" "$((Y + HEIGHT*4/5))" click 1
stage=$(wait_window '^Aurora Stage$')
sleep .6
xprop -id "$stage" _NET_WM_STRUT_PARTIAL | grep -F '128, 0, 0, 0'
xdotool mousemove 64 398 click 1
sleep .5
xdotool getactivewindow getwindowname | grep -Ei 'aurora|Thunar'
xdotool mousemove 994 798
sleep .4
scrot -o .screens/stage.png
# Left tile action from the app menu. A full-size Thunar normally spans 820 px.
xdotool mousemove 77 17 click 1
sleep .3
xdotool key Home Return
sleep .5
xdotool getactivewindow getwindowgeometry --shell
eval "$(xdotool getactivewindow getwindowgeometry --shell)"
(( WIDTH > 620 && WIDTH <= 656 ))
scrot -o .screens/tiled.png
# xdotool reports the client size. Also assert that the decorated frame
# fits above the Dock and lines up with the left and top work area edges.
PYTHONPATH=/opt/aurora python3 - "$WINDOW" <<'PYTEST'
import sys
from xscreen import Screen
screen = Screen()
window = screen.connection.create_resource_object("window", int(sys.argv[1]))
frame = screen.frame(window)
print("Left tile:", frame)
assert frame == (128, 34, 656, 824), frame
PYTEST
thunar=$WINDOW
check_tile() {
    PYTHONPATH=/opt/aurora python3 - "$thunar" "$@" <<'PYTEST'
import sys, time
from xscreen import Screen
screen = Screen()
window = screen.connection.create_resource_object("window", int(sys.argv[1]))
expected = tuple(map(int, sys.argv[2:]))
for _ in range(30):
    frame = screen.frame(window)
    if frame == expected:
        break
    time.sleep(.1)
print("Fold tile:", frame)
assert frame == expected, (frame, expected)
PYTEST
}
# Feed the live GTK bar 1.24 Mbps down and 125 kbps up. The next resize
# dismisses the notice so it cannot cover later screenshots.
if [[ -z ${1:-} ]]; then
    timeout 3 bash -c 'printf "1000 0 0\n2000 155000 15625\n" >"$AURORA_TRAFFIC"'
    rm "$AURORA_TRAFFIC"
    sleep 1.3
    xdotool mousemove 1130 17 click 1
    notice=$(wait_window '^Aurora notice$')
    sleep .2
    eval "$(xdotool getwindowgeometry --shell "$notice")"
    (( X >= 0 && X + WIDTH <= 1440 && Y >= 34 && Y + HEIGHT <= 858 ))
    scrot -o .screens/traffic.png
fi
# A cover-width viewport hides Stage while preserving a search query.
bar=$(wait_window '^Aurora bar$')
desktop=$(wait_window '^Aurora desktop$')
xdotool key ctrl+alt+space
wait_window '^Aurora Search$'
xdotool type terminal
xrandr --fb 420x860 --output screen --off
geometry_check 420 "$bar"
geometry_check 420 "$desktop"
sleep .6
if xdotool search --onlyvisible --name '^Aurora Stage$'; then exit 1; fi
# Work height is 860 - 42 - (33 + 20 + 18) = 747. The top gets 373.
check_tile 0 42 420 373
wait_window '^Aurora Search$'
scrot -o .screens/cover-search.png
xdotool key Escape
xrandr --fb 1440x960 --output screen --mode 1440x960
geometry_check 1440 "$bar"
geometry_check 1440 "$desktop"
wait_window '^Aurora Stage$'
sleep .5
check_tile 128 34 656 824
dock_click 3
wait_window 'Aurora Start.*Firefox|Firefox.*Aurora Start'
xdotool mousemove 1100 837
sleep 1
xdotool getactivewindow getwindowgeometry --shell
scrot -o .screens/gtk-browser.png
kill -0 "$pid"
if grep -Eq 'Traceback|Gtk-CRITICAL|GLib-CRITICAL' .screens/"$geometry".log; then exit 1; fi

    sleep .3
    scrot -o .screens/cluster-no-host.png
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
    dock_click 2
    wait_window '^Aurora Search$'
    xdotool key Page_Down
    sleep .4
    scrot -o .screens/compact-search.png
    xdotool type codex
    xdotool key Return
    wait_window '^Aurora Dev$'
    sleep .5
    scrot -o .screens/compact-dev.png
    ! grep -q 'Traceback (most recent call last)' .screens/"$geometry".log
    exit
fi
scrot -o .screens/empty.png
dock_click 1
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
# Show the controls, turn on Stage and switch to Thunar from the first card.
xdotool key alt+F9
sleep .4
xdotool mousemove 1272 17 click 1
controls=$(wait_window '^Aurora Control Center$')
sleep .5
scrot -o .screens/controls.png
eval "$(xdotool getwindowgeometry --shell "$controls")"
xdotool mousemove "$((X + WIDTH/4))" "$((Y + HEIGHT*4/5))" click 1
stage=$(wait_window '^Aurora Stage$')
sleep .6
xprop -id "$stage" _NET_WM_STRUT_PARTIAL | grep -F '128, 0, 0, 0'
xdotool mousemove 64 398 click 1
sleep .5
xdotool getactivewindow getwindowname | grep -Ei 'aurora|Thunar'
xdotool mousemove 994 798
sleep .4
scrot -o .screens/stage.png
# Left tile action from the app menu. A full-size Thunar normally spans 820 px.
xdotool mousemove 77 17 click 1
sleep .3
xdotool key Home Return
sleep .5
xdotool getactivewindow getwindowgeometry --shell
eval "$(xdotool getactivewindow getwindowgeometry --shell)"
(( WIDTH > 620 && WIDTH <= 656 ))
scrot -o .screens/tiled.png
# xdotool reports the client size. Also assert that the decorated frame
# fits above the Dock and lines up with the left and top work area edges.
PYTHONPATH=/opt/aurora python3 - "$WINDOW" <<'PYTEST'
import sys
from xscreen import Screen
screen = Screen()
window = screen.connection.create_resource_object("window", int(sys.argv[1]))
frame = screen.frame(window)
print("Left tile:", frame)
assert frame == (128, 34, 656, 824), frame
PYTEST
thunar=$WINDOW
check_tile() {
    PYTHONPATH=/opt/aurora python3 - "$thunar" "$@" <<'PYTEST'
import sys, time
from xscreen import Screen
screen = Screen()
window = screen.connection.create_resource_object("window", int(sys.argv[1]))
expected = tuple(map(int, sys.argv[2:]))
for _ in range(30):
    frame = screen.frame(window)
    if frame == expected:
        break
    time.sleep(.1)
print("Fold tile:", frame)
assert frame == expected, (frame, expected)
PYTEST
}
# Feed the live GTK bar 1.24 Mbps down and 125 kbps up. The next resize
# dismisses the notice so it cannot cover later screenshots.
if [[ -z ${1:-} ]]; then
    timeout 3 bash -c 'printf "1000 0 0\n2000 155000 15625\n" >"$AURORA_TRAFFIC"'
    rm "$AURORA_TRAFFIC"
    sleep 1.3
    xdotool mousemove 1130 17 click 1
    notice=$(wait_window '^Aurora notice$')
    sleep .2
    eval "$(xdotool getwindowgeometry --shell "$notice")"
    (( X >= 0 && X + WIDTH <= 1440 && Y >= 34 && Y + HEIGHT <= 858 ))
    scrot -o .screens/traffic.png
fi
# A cover-width viewport hides Stage while preserving a search query.
bar=$(wait_window '^Aurora bar$')
desktop=$(wait_window '^Aurora desktop$')
xdotool key ctrl+alt+space
wait_window '^Aurora Search$'
xdotool type terminal
xrandr --fb 420x860 --output screen --off
geometry_check 420 "$bar"
geometry_check 420 "$desktop"
sleep .6
if xdotool search --onlyvisible --name '^Aurora Stage$'; then exit 1; fi
# Work height is 860 - 42 - (33 + 20 + 18) = 747. The top gets 373.
check_tile 0 42 420 373
wait_window '^Aurora Search$'
scrot -o .screens/cover-search.png
xdotool key Escape
xrandr --fb 1440x960 --output screen --mode 1440x960
geometry_check 1440 "$bar"
geometry_check 1440 "$desktop"
wait_window '^Aurora Stage$'
sleep .5
check_tile 128 34 656 824
dock_click 3
wait_window 'Aurora Start.*Firefox|Firefox.*Aurora Start'
xdotool mousemove 1100 837
sleep 1
xdotool getactivewindow getwindowgeometry --shell
scrot -o .screens/gtk-browser.png
kill -0 "$pid"
if grep -Eq 'Traceback|Gtk-CRITICAL|GLib-CRITICAL' .screens/"$geometry".log; then exit 1; fi

    sleep .6
    dock_click 2
    picker=$(wait_window '^Aurora Search$')
    sleep .3
    xdotool type terminal
    sleep .25
    xdotool mousemove --window "$picker" 60 220 click 1
    sleep .2
    wait_window '^Aurora Search$'
    xdotool mousemove --window "$picker" 60 76 click 1
    timeout 15 xdotool search --sync --onlyvisible --class '^XTerm$'
    sleep .5
    scrot -o .screens/safe-terminal.png
    # Tap the browser with the menu open. Neither the menu nor a grab may swallow it.
    xdotool mousemove 23 17 click 1
    wait_window '^Aurora Menu$'
    dock_click 3
    wait_window 'Aurora Start.*Firefox|Firefox.*Aurora Start'
    sleep 1
    scrot -o .screens/firefox.png
    # A tab can crash while Firefox stays open. Reach Links without right-click.
    xdotool mousemove 23 17 click 1
    wait_window '^Aurora Menu$'
    xdotool mousemove 120 286 click 1
    sleep 2
    xwininfo -root -tree | grep -iE 'links|firefox'
    wait_window 'Links .*Aurora Start Lite'
    scrot -o .screens/links.png
    python3 /src/tests/page.py links
    dock_click 3
    sleep .5
    xdotool getactivewindow getwindowname | grep 'Aurora Start.*Firefox'
    # A mapped window alone doesn't catch a crashed content process.
    # Navigate to a local HTTP origin, then check JavaScript in the new tab.
    python3 /src/tests/page.py
    # Check the menu with the bridge absent, as on an older launcher.
    xdotool mousemove 23 17 click 1
    wait_window '^Aurora Menu$'
    xdotool mousemove 120 618 click 1
    wait_window '^Aurora Cluster$'
    sleep .3
    scrot -o .screens/cluster-no-host.png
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
    dock_click 2
    wait_window '^Aurora Search$'
    xdotool key Page_Down
    sleep .4
    scrot -o .screens/compact-search.png
    xdotool type codex
    xdotool key Return
    wait_window '^Aurora Dev$'
    sleep .5
    scrot -o .screens/compact-dev.png
    ! grep -q 'Traceback (most recent call last)' .screens/"$geometry".log
    exit
fi
scrot -o .screens/empty.png
dock_click 1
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
# Show the controls, turn on Stage and switch to Thunar from the first card.
xdotool key alt+F9
sleep .4
xdotool mousemove 1272 17 click 1
controls=$(wait_window '^Aurora Control Center$')
sleep .5
scrot -o .screens/controls.png
eval "$(xdotool getwindowgeometry --shell "$controls")"
xdotool mousemove "$((X + WIDTH/4))" "$((Y + HEIGHT*4/5))" click 1
stage=$(wait_window '^Aurora Stage$')
sleep .6
xprop -id "$stage" _NET_WM_STRUT_PARTIAL | grep -F '128, 0, 0, 0'
xdotool mousemove 64 398 click 1
sleep .5
xdotool getactivewindow getwindowname | grep -Ei 'aurora|Thunar'
xdotool mousemove 994 798
sleep .4
scrot -o .screens/stage.png
# Left tile action from the app menu. A full-size Thunar normally spans 820 px.
xdotool mousemove 77 17 click 1
sleep .3
xdotool key Home Return
sleep .5
xdotool getactivewindow getwindowgeometry --shell
eval "$(xdotool getactivewindow getwindowgeometry --shell)"
(( WIDTH > 620 && WIDTH <= 656 ))
scrot -o .screens/tiled.png
# xdotool reports the client size. Also assert that the decorated frame
# fits above the Dock and lines up with the left and top work area edges.
PYTHONPATH=/opt/aurora python3 - "$WINDOW" <<'PYTEST'
import sys
from xscreen import Screen
screen = Screen()
window = screen.connection.create_resource_object("window", int(sys.argv[1]))
frame = screen.frame(window)
print("Left tile:", frame)
assert frame == (128, 34, 656, 824), frame
PYTEST
thunar=$WINDOW
check_tile() {
    PYTHONPATH=/opt/aurora python3 - "$thunar" "$@" <<'PYTEST'
import sys, time
from xscreen import Screen
screen = Screen()
window = screen.connection.create_resource_object("window", int(sys.argv[1]))
expected = tuple(map(int, sys.argv[2:]))
for _ in range(30):
    frame = screen.frame(window)
    if frame == expected:
        break
    time.sleep(.1)
print("Fold tile:", frame)
assert frame == expected, (frame, expected)
PYTEST
}
# Feed the live GTK bar 1.24 Mbps down and 125 kbps up. The next resize
# dismisses the notice so it cannot cover later screenshots.
if [[ -z ${1:-} ]]; then
    timeout 3 bash -c 'printf "1000 0 0\n2000 155000 15625\n" >"$AURORA_TRAFFIC"'
    rm "$AURORA_TRAFFIC"
    sleep 1.3
    xdotool mousemove 1130 17 click 1
    notice=$(wait_window '^Aurora notice$')
    sleep .2
    eval "$(xdotool getwindowgeometry --shell "$notice")"
    (( X >= 0 && X + WIDTH <= 1440 && Y >= 34 && Y + HEIGHT <= 858 ))
    scrot -o .screens/traffic.png
fi
# A cover-width viewport hides Stage while preserving a search query.
bar=$(wait_window '^Aurora bar$')
desktop=$(wait_window '^Aurora desktop$')
xdotool key ctrl+alt+space
wait_window '^Aurora Search$'
xdotool type terminal
xrandr --fb 420x860 --output screen --off
geometry_check 420 "$bar"
geometry_check 420 "$desktop"
sleep .6
if xdotool search --onlyvisible --name '^Aurora Stage$'; then exit 1; fi
# Work height is 860 - 42 - (33 + 20 + 18) = 747. The top gets 373.
check_tile 0 42 420 373
wait_window '^Aurora Search$'
scrot -o .screens/cover-search.png
xdotool key Escape
xrandr --fb 1440x960 --output screen --mode 1440x960
geometry_check 1440 "$bar"
geometry_check 1440 "$desktop"
wait_window '^Aurora Stage$'
sleep .5
check_tile 128 34 656 824
dock_click 3
wait_window 'Aurora Start.*Firefox|Firefox.*Aurora Start'
xdotool mousemove 1100 837
sleep 1
xdotool getactivewindow getwindowgeometry --shell
scrot -o .screens/gtk-browser.png
kill -0 "$pid"
if grep -Eq 'Traceback|Gtk-CRITICAL|GLib-CRITICAL' .screens/"$geometry".log; then exit 1; fi
