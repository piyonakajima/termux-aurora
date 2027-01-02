#!/usr/bin/env bash
# Runs on Linux with Bash, Python 3, util-linux and coreutils. No Android or network required.
set -euo pipefail
src=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
tmp=$(mktemp -d /tmp/aurora-test.XXXXXXXX)
trap 'rm -rf -- "$tmp"' EXIT
export PREFIX=$tmp/usr HOME=$tmp/home PATH=$tmp/usr/bin:$PATH
repo="$tmp/Aurora with spaces"
mkdir -p "$PREFIX/bin" "$PREFIX/tmp/.X11-unix" "$repo/desktop" "$repo/bin" "$HOME"
cp "$src/install.sh" "$repo"
cp "$src/bin/aurora" "$repo/bin"
mkdir -p "$repo/compat"
cp "$src/compat/traffic.dex.b64" "$src/compat/"aurora_*.py "$src/compat/aurora_sd_install.sh" "$repo/compat"
# Exercise the live half of the guest doctor with fake X11 and sound responses.
{ printf 'set -euo pipefail\nresult=0\n'; sed -n '/^# Query the same socket/,$p' "$src/desktop/doctor.sh"; } >"$PREFIX/live-doctor"
# Some CI sandboxes prohibit AF_UNIX. In that case model socket readiness
# with a FIFO, changing only the file-type predicate in the disposable copy.
if ! python3 -c 'import socket; socket.socket(socket.AF_UNIX).close()' 2>/dev/null; then
    export MOCK_FIFO=1
    sed -i -e 's/\[\[ -S \$socket \]\]/[[ -p $socket ]]/g' \
        -e 's|-S \$audio_dir/native|-p $audio_dir/native|g' "$repo/bin/aurora"
fi
# Help remains available before installation and cannot launch system commands.
for topic in "" black install fold browser cast audio dev auto server cluster llm draw world midi; do
    env -u PREFIX bash "$repo/bin/aurora" help "$topic" | grep -F 'aurora' >/dev/null
done
if bash "$repo/bin/aurora" help unknown >/dev/null 2>&1; then exit 1; fi
touch "$repo/desktop/provision.sh"
ln -s "$(command -v bash)" "$PREFIX/bin/bash"
cd "$repo"
cat >"$PREFIX/bin/pkg" <<'MOCK'
#!/usr/bin/env bash
echo "pkg $*" >>"$PREFIX/log"
MOCK
cat >"$PREFIX/bin/proot-distro" <<'MOCK'
#!/usr/bin/env bash
set -eu
ready=
audio=
cookie=
cast=
args=()
for option in "$@"; do
    if [[ $option == AURORA_READY_DIR=/tmp/.X11-unix/aurora-ready.* ]]; then
        ready=$PREFIX/tmp/${option#AURORA_READY_DIR=/tmp/}
        [[ -d $ready && ! -e $ready/ready ]]
    elif [[ $option == AURORA_CAST=* ]]; then
        [[ -z $cast && $option == AURORA_CAST=/tmp/.X11-unix/aurora.????????/open ]]
        cast=$PREFIX/tmp/${option#AURORA_CAST=/tmp/}
        [[ -p $cast && ! -L $cast && $(stat -c %a -- "$cast") == 600 ]]
    elif [[ $option == AURORA_CLUSTER=* ]]; then
        cluster=$PREFIX/tmp/${option#AURORA_CLUSTER=/tmp/}
        [[ $cluster == "${cast%/*}" && -p $cluster/request && -p $cluster/reply &&
           $(stat -c %a -- "$cluster/request") == 600 && $(stat -c %a -- "$cluster/reply") == 600 ]]
        if [[ ${MOCK_CLUSTER:-} == yes ]]; then
            exec 5<>"$cluster/reply"
            printf 'probe\n' >"$cluster/request"
            IFS= read -t 8 -r -u 5 event
            [[ $event == *'"status":"ready"'* && $event == *'DemoGPU'* ]]
            echo 'gpu received' >>"$PREFIX/log"
        fi
    elif [[ $option == AURORA_DRAW=* ]]; then
        dir=$PREFIX/tmp/${option#AURORA_DRAW=/tmp/}
        [[ $dir == "${cast%/*}" && -p $dir/draw-in && -p $dir/draw-out &&
           $(stat -c %a -- "$dir/draw-in") == 600 && $(stat -c %a -- "$dir/draw-out") == 600 ]]
        if [[ ${MOCK_DRAW:-} == yes ]]; then
            exec 4<>"$dir/draw-out"
            printf '0123456789abcdef01234567 status \n' >"$dir/draw-in"
            IFS= read -t 8 -r -u 4 event
            [[ $event == *'"status":"missing"'* ]]
            echo 'draw received' >>"$PREFIX/log"
        fi
    elif [[ $option == AURORA_QWEN=* ]]; then
        dir=$PREFIX/tmp/${option#AURORA_QWEN=/tmp/}
        [[ $dir == "${cast%/*}" && -p $dir/qwen-in && -p $dir/qwen-out &&
           $(stat -c %a -- "$dir/qwen-in") == 600 && $(stat -c %a -- "$dir/qwen-out") == 600 ]]
        if [[ ${MOCK_QWEN:-} == yes ]]; then
            exec 4<>"$dir/qwen-out"
            printf '0123456789abcdef01234567 status \n' >"$dir/qwen-in"
            IFS= read -t 8 -r -u 4 event
            [[ $event == *'"status":"missing"'* ]]
            echo 'qwen received' >>"$PREFIX/log"
        fi
    elif [[ $option == AURORA_TRAFFIC=* ]]; then
        meter=$PREFIX/tmp/${option#AURORA_TRAFFIC=/tmp/}
        [[ $meter == "${cast%/*}/traffic" && -p $meter && ! -L $meter && $(stat -c %a -- "$meter") == 600 ]]
        if [[ ${MOCK_TRAFFIC:-} == yes ]]; then
            exec 6<>"$meter"
            IFS= read -t 4 -r -u 6 sample
            [[ $sample == '1000 30 40' ]]
            echo 'traffic received' >>"$PREFIX/log"
        fi
    elif [[ $option == PULSE_SERVER=unix:/tmp/.X11-unix/au.????????/native ]]; then
        audio=$PREFIX/tmp/${option#PULSE_SERVER=unix:/tmp/}
    elif [[ $option == PULSE_COOKIE=/tmp/.X11-unix/au.????????/cookie ]]; then
        cookie=$PREFIX/tmp/${option#PULSE_COOKIE=/tmp/}
    else
        args+=("$option")
    fi
done
echo "pd ${args[*]}" >>"$PREFIX/log"
if [[ -n ${PD_PROOT_BIN:-} ]]; then
    [[ $(command -v proot) == "$PD_PROOT_BIN" ]]
    echo "runtime ${PROOT_NO_SECCOMP:-fast} $PD_PROOT_BIN ${!#}" >>"$PREFIX/log"
fi
case "$1 ${2:-}" in
    'install --help') echo '--name' ;;
    'login --help') echo "${MOCK_OPTIONS:---isolated --shared-x11}" ;;
    'list --quiet') echo unrelated; if [[ -e $PREFIX/container ]]; then echo aurora; fi ;;
    'install --name')
        [[ $3 == aurora && $4 == debian:trixie && ! -e $PREFIX/container ]]
        touch "$PREFIX/container"
        ;;
    'copy aurora:/etc/aurora-termux-v1') cp "$PREFIX/owner" "$3" ;;
    'copy '*)
        [[ $3 == aurora:/etc/aurora-termux-v1 ]]
        cp "$2" "$PREFIX/owner"
        ;;
    # Older releases may print usage and succeed for unrecognized commands.
    'kill '*|'ps '*) echo 'Usage: proot-distro ...' ;;
    'login aurora')
        if [[ ${7:-} == /opt/aurora/piyo-band-player ]]; then
            [[ $3 == --isolated && $4 == --user && $5 == aurora && $6 == -- ]]
            if [[ $8 == --check && $# == 8 ]]; then exit 0; fi
            [[ $8 == --import && $# == 9 && $9 != */* ]]
            echo "$9" >"$PREFIX/import-name"
            cat >"$PREFIX/import-midi"
            exit 0
        fi
        if [[ ${9:-} == /opt/aurora/auto.py ]]; then
            [[ $3 == --isolated && $4 == --user && $5 == aurora && $6 == -- &&
               $7 == /usr/bin/python3 && $8 == -I && ! -e /proc/$$/fd/9 ]]
            shift 9
            case $1 in
                check|check-hermes) exit "${MOCK_CHECK:-0}" ;;
                active) [[ -e $PREFIX/worker ]] ;;
                run|run-hermes)
                    echo 'private diagnostic'
                    [[ -z ${MOCK_EXIT:-} && ! -e /proc/$$/fd/7 ]]
                    touch "$PREFIX/worker"
                    for ((i=0; i<200; i++)); do
                        [[ -f $PREFIX/worker ]] || exit 0
                        sleep .05
                    done
                    exit 1 ;;
                stop) rm -f "$PREFIX/worker" ;;
                status) echo 'worker status' ;;
                add) printf '%s\0' "$@" >"$PREFIX/add" ;;
                list|review|cancel|retry|once|install-hermes|telegram-on|telegram-off) exit "${MOCK_AUTO:-0}" ;;
                *) exit 2 ;;
            esac
            exit 0
        fi
        if [[ ${8:-} == -ec ]]; then
            [[ $# == 9 && $3 == --isolated && $4 == --user && $5 == root && $6 == -- &&
               $7 == /bin/bash && $9 == 'command -v curl >/dev/null || { apt-get update && apt-get install -y --no-install-recommends curl; }' ]]
            exit "${MOCK_CURL:-0}"
        fi
        case ${!#} in
            'echo aurora-bash-ready')
                [[ $3 == --isolated && $4 == -- && $5 == /bin/bash ]]
                if [[ -z ${MOCK_BASH_FAIL:-} ]]; then echo aurora-bash-ready; fi
                exit "${MOCK_BASH_FAIL:-0}" ;;
            --dev-only)
                [[ $3 == --isolated && $4 == --bind && $5 == "$PWD/desktop:/mnt" && $8 == /mnt/provision.sh && $# == 9 ]]
                if [[ -z ${MOCK_DEPLOY_FAIL:-} ]]; then echo aurora-dev-ready; fi
                ;;
            --desktop-only)
                [[ $3 == --isolated && $4 == --bind && $5 == "$PWD/desktop:/mnt" && $8 == /mnt/provision.sh && $# == 9 ]]
                if [[ -z ${MOCK_DEPLOY_FAIL:-} ]]; then echo aurora-desktop-ready; fi
                ;;
            /mnt/provision.sh)
                [[ $3 == --isolated && $4 == --bind && $5 == "$PWD/desktop:/mnt" && $# == 8 ]]
                exit "${MOCK_PROVISION:-0}"
                ;;
            -se)
                [[ $3 == --isolated && $4 == --no-sysvipc && $5 == --bind &&
                   $6 == "$PWD/desktop:/mnt" && $7 == -- && $8 == /bin/bash && $# == 9 ]]
                # Run the real selective install against the disposable desktop.
                sed 's|^live=/opt/aurora$|live=$PREFIX/live|;s|/mnt/browser.py|../new-browser.py|g' |
                    bash -se
                ;;
            /opt/aurora/start.sh)
                [[ -e $PREFIX/tmp/.X11-unix/X1 && -n $cast ]]
                if [[ ${MOCK_AUDIO:-} == failed ]]; then
                    [[ -z $audio && -z $cookie ]]
                else
                    [[ -e $audio && -s $cookie && $cookie == "${audio%/*}/cookie" ]]
                fi
                if [[ -n ${MOCK_BRIDGE:-} ]]; then
                    if [[ $MOCK_BRIDGE == xY ]]; then
                        [[ " $* " == *" AURORA_ANDROID=/tmp/${cast#"$PREFIX/tmp/"} "* ]]
                    else
                        [[ " $* " != *" AURORA_ANDROID="* ]]
                    fi
                    # Wait for the actual intent, keeping the session alive until am logs it.
                    exec 7<>"$PREFIX/intent-ack"
                    printf '%s' "$MOCK_BRIDGE" >"$cast"
                    IFS= read -t 6 -r -u 7 intent
                    [[ -n $intent ]]
                    exit 0
                fi
                if [[ ${MOCK_STAY:-} == stalled ]]; then
                    # Acknowledge TERM but stay alive until explicitly released.
                    trap 'touch "$PREFIX/term"' TERM
                    echo "$$" >"$PREFIX/session"
                    for ((n=0; n<300; n++)); do
                        [[ -e $PREFIX/release ]] && break
                        sleep .05
                    done
                    touch "$PREFIX/finished"
                    exit 0
                fi
                if [[ -n ${MOCK_STAY:-} ]]; then
                    echo "$$" >"$PREFIX/session"
                    exec sleep 20
                fi
                if [[ -n ${MOCK_LATE:-} ]]; then
                    sleep .6
                    mkdir "$ready/ready"
                    echo 'late desktop ready'
                    exit 0
                fi
                if [[ -n $ready && ${MOCK_SESSION:-0} == 0 ]]; then
                    # Keep the session alive while the launcher opens the app.
                    sleep .3
                    echo 'desktop ready' >>"$PREFIX/log"
                    mkdir "$ready/ready"
                    for ((n=0; n<120; n++)); do
                        if [[ -f $PREFIX/switched || -f $PREFIX/denied ]]; then exit 0; fi
                        sleep .02
                    done
                    exit 9
                fi
                exit "${MOCK_SESSION:-0}"
                ;;
            --phone)
                [[ $# == 10 && $3 == --isolated && $4 == --user && $5 == aurora &&
                   $6 == -- && $7 == /usr/bin/python3 && $8 == -I ]]
                if [[ $9 == - ]]; then
                    [[ $(cat) == phone-source ]]
                else
                    [[ $9 == /opt/aurora/codex_login.py ]]
                fi
                case ${MOCK_PHONE:-ok} in
                    ready) echo ready; exit 0 ;;
                    bad) echo 'https://auth.openai.com.invalid/oauth/authorize?state=example'; exit 0 ;;
                    error) exit 2 ;;
                esac
                echo 'https://auth.openai.com/oauth/authorize?state=example&code_challenge=mock'
                if [[ ${MOCK_PHONE:-ok} != cancelled ]]; then echo complete; fi
                ;;
            --check|--youtube|--desktop)
                [[ $# == 11 && $3 == --isolated && $4 == --user && $5 == aurora && $6 == --no-sysvipc &&
                    $7 == -- && $8 == /usr/bin/python3 && $9 == -I ]]
                if [[ ${10} == - ]]; then
                    [[ $(cat) == source-firefox ]]
                else
                    [[ ${10} == /opt/aurora/firefox_probe.py ]]
                fi
                exit "${MOCK_NET:-0}" ;;
            /opt/aurora/netcheck.py|/opt/aurora/firefox_probe.py)
                [[ $# == 9 && $3 == --isolated && $4 == --user && $5 == aurora && $6 == -- &&
                    $7 == /usr/bin/python3 && $8 == -I ]]
                exit "${MOCK_NET:-0}" ;;
            --dns|-)
                [[ $3 == --isolated && $4 == --user && $5 == aurora && $6 == -- &&
                    $7 == /usr/bin/python3 && $8 == -I ]]
                if [[ $9 == - ]]; then
                    [[ $(cat) == source-"$MOCK_PROBE" ]]
                else
                    [[ $9 == /opt/aurora/netcheck.py && ${10} == --dns ]]
                fi
                exit "${MOCK_NET:-0}" ;;
            /opt/aurora/doctor.sh)
                if [[ " $* " == *' DISPLAY=:1 '* ]]; then
                    [[ -e $audio && -s $cookie && $cookie == "${audio%/*}/cookie" ]]
                    DISPLAY=:1 PULSE_SERVER="unix:/tmp/${audio#"$PREFIX/tmp/"}" \
                        PULSE_COOKIE="/tmp/${cookie#"$PREFIX/tmp/"}" bash "$PREFIX/live-doctor"
                fi
                ;;
            /opt/aurora/dev-deps.sh)
                [[ $4 == --user && $5 == root && $# == 8 ]]
                exit "${MOCK_DEPS:-0}" ;;
            install|doctor|verify|live|files|claude|codex|cmux|tmux|pair|mix|login|status|review)
                [[ $4 == --user && $5 == aurora && $6 == -- && $7 == /usr/local/bin/aurora-dev ]]
                exit "${MOCK_DEV:-0}" ;;
            root|aurora) ;;
            *) exit 2 ;;
        esac
        ;;
    *) exit 2 ;;
esac
MOCK
cat >"$PREFIX/bin/termux-x11" <<'MOCK'
#!/usr/bin/env python3
import os, signal, socket, sys
from pathlib import Path
prefix = Path(os.environ['PREFIX'])
assert os.environ['TMPDIR'] == str(prefix / 'tmp')
assert 'TERMUX_X11_XSTARTUP' not in os.environ
with (prefix / 'log').open('a') as log:
    print('x11', *sys.argv[1:], file=log)
if 'MOCK_XFAIL' in os.environ:
    sys.exit(3)
path = prefix / 'tmp/.X11-unix/X1'
signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
if 'MOCK_FIFO' in os.environ:
    os.mkfifo(path)
else:
    sock = socket.socket(socket.AF_UNIX)
    if path.is_socket():
        path.unlink()  # model X11 reclaiming a stale socket
    sock.bind(str(path))
    sock.listen()
try:
    signal.pause()
finally:
    path.unlink()
MOCK
cat >"$PREFIX/bin/pulseaudio" <<'MOCK'
#!/usr/bin/env python3
import os, signal, socket, sys
from pathlib import Path
prefix = Path(os.environ["PREFIX"])
d = Path(os.environ["PULSE_RUNTIME_PATH"])
assert d.parent == prefix / "tmp/.X11-unix" and d.name.startswith("au.")
assert d.stat().st_mode & 0o777 == 0o700
assert os.environ["PULSE_STATE_PATH"] == str(d / "state")
driver = sys.argv[-5].split()[0]
assert driver in ("module-aaudio-sink", "module-sles-sink")
assert sys.argv[1:] == [
    "-n", "--daemonize=no", "--use-pid-file=no", "--exit-idle-time=-1",
    "--disable-shm=yes", "--disallow-module-loading=yes", "--disallow-exit=yes", "--log-level=error",
    "-L", f"{driver} sink_name=aurora", "-L", "module-suspend-on-idle",
    "-L", f"module-native-protocol-unix socket={d}/native auth-cookie={d}/cookie"]
with (prefix / "log").open("a") as log:
    print("pa", driver, file=log)
if os.getenv("MOCK_AUDIO") == "sles" and driver == "module-aaudio-sink":
    sys.exit(1)
signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
(d / "state").mkdir()
(d / "cookie").write_bytes(bytes(256))
if "MOCK_FIFO" in os.environ:
    os.mkfifo(d / "native")
else:
    sock = socket.socket(socket.AF_UNIX)
    sock.bind(str(d / "native"))
    sock.listen()
signal.pause()
MOCK
cat >"$PREFIX/bin/pactl" <<'MOCK'
#!/usr/bin/env bash
set -eu
[[ $* == 'list short sinks' && $PULSE_SERVER == unix:"${PULSE_COOKIE%/*}/native" ]]
[[ -s $PULSE_COOKIE || -s $PREFIX/tmp/${PULSE_COOKIE#/tmp/} ]]
if [[ ${MOCK_AUDIO:-} == failed ]]; then echo "private $PULSE_COOKIE" >&2; exit 1; fi
printf '0\taurora\tmodule-aaudio-sink.c\tprivate\tSUSPENDED\n'
MOCK
cat >"$PREFIX/bin/dpkg-query" <<'MOCK'
#!/usr/bin/env bash
if [[ ${*: -1} == proot ]]; then echo "${TEST_VERSION:-5.1.107.80}"; exit; fi
echo 'proot-distro  5.test'
MOCK
cat >"$PREFIX/bin/xprop" <<'MOCK'
#!/usr/bin/env bash
if [[ $1 == -root ]]; then echo 'window id # 0xa0f'; exit; fi
[[ $2 == 0xa0f && -z ${MOCK_NO_WM:-} ]] || exit 1
if [[ $3 == _NET_SUPPORTING_WM_CHECK ]]; then
    echo "window id # ${MOCK_OWNER_ID:-0xa0f}"
    exit 0
fi
echo 'Openbox'
MOCK
cat >"$PREFIX/bin/xwininfo" <<'MOCK'
#!/usr/bin/env bash
echo 'Width: 1080'
echo 'Height: 2400'
echo '"Aurora bar" "Aurora dock" "private"'
MOCK
chmod +x "$PREFIX/bin/"{pulseaudio,pactl,dpkg-query,xprop,xwininfo}
cat >"$PREFIX/bin/am" <<'MOCK'
#!/usr/bin/env bash
echo "am $*" >>"$PREFIX/log"
if [[ -n ${MOCK_BRIDGE:-} ]]; then echo "$*" >"$PREFIX/intent-ack"; fi
case ${MOCK_AM:-} in
    fail) exit 1 ;;
    error) echo 'Error: Activity not started'; exit 0 ;;
    denied) touch "$PREFIX/denied"; echo 'Permission Denial: private details' >&2; exit 0 ;;
    foreground) echo 'Warning: Activity not started, its current task has been brought to the front.' >&2 ;;
esac
if [[ ${!#} == com.termux.x11/com.termux.x11.MainActivity ]]; then
    touch "$PREFIX/switched"
fi
MOCK
cat >"$PREFIX/bin/pm" <<'MOCK'
#!/usr/bin/env bash
echo 'package:/data/app/com.termux.x11/base.apk'
MOCK
cat >"$PREFIX/bin/termux-x11-preference" <<'MOCK'
#!/usr/bin/env bash
echo "pref $*" >>"$PREFIX/log"
if [[ $1 == list ]]; then
    echo '"displayResolutionMode"="native"'
    echo '"displayFilteringMode"="nearest"'
    echo '"unrelated"="private"'
fi
MOCK
chmod +x "$PREFIX/bin/"{termux-x11,termux-x11-preference,am,pm,pkg,proot-distro}
expect_failure() {
    if "$@" >"$tmp/output" 2>&1; then
        printf 'Unexpected success: %s\n' "$*" >&2
        exit 1
    fi
}
logged() { grep -Fqx -- "$*" "$PREFIX/log" || { cat "$PREFIX/log" >&2; exit 1; }; }
launcher="$PREFIX/bin/aurora"
printf 'unrelated\n' >"$launcher"
expect_failure bash install.sh
[[ $(<"$launcher") == unrelated && ! -e $PREFIX/log ]]
rm "$launcher"
MOCK_OPTIONS=--shared-tmp expect_failure bash install.sh
[[ ! -e $PREFIX/container ]]
touch "$PREFIX/container"
expect_failure bash install.sh
[[ ! -e $PREFIX/owner && ! -e $launcher ]]
rm "$PREFIX/container"
for status in 0 1 139; do
    MOCK_BASH_FAIL=$status expect_failure bash install.sh
    grep -q 'pkg install proot proot-distro' "$tmp/output"
    if grep -Fq '/mnt/provision.sh' "$PREFIX/log"; then exit 1; fi
    [[ -e $PREFIX/owner && ! -e $launcher ]]
done
MOCK_PROVISION=1 expect_failure bash install.sh
grep -q 'bash start.sh help install' "$tmp/output"
grep -q 'Debian のパッケージとデスクトップの検査' "$tmp/output"
[[ -e $PREFIX/owner && ! -e $launcher ]]
bash install.sh >/dev/null
bash install.sh >/dev/null
[[ $(grep -c '^pd install --name' "$PREFIX/log") == 1 ]]
[[ $(head -n 1 "$launcher") == "#!$PREFIX/bin/bash" ]]
grep -q '^pkg install .* pulseaudio' "$PREFIX/log"
packages=$(grep -c '^pkg ' "$PREFIX/log")
MOCK_DEPLOY_FAIL=1 expect_failure bash install.sh --dev-only
bash install.sh --dev-only
MOCK_DEPLOY_FAIL=1 expect_failure bash install.sh --desktop-only
bash install.sh --desktop-only
[[ $(stat -c %a "$PREFIX/libexec/aurora-traffic.dex") == 400 ]]
base64 -d <compat/traffic.dex.b64 | cmp - "$PREFIX/libexec/aurora-traffic.dex"
[[ $(grep -c '^pkg ' "$PREFIX/log") == "$packages" ]]
aurora midi check
mkdir -p "$HOME/storage/downloads"
track="$HOME/storage/downloads/テスト 1.MiDi"
printf 'MThd\000\000\000\006\000\000\000\001\001\340MTrk\000\000\000\004\000\377\057\000' >"$track"
expect_failure aurora midi "$PREFIX/owner"
expect_failure aurora midi "$track" "$track"
expect_failure aurora midi <<<2
aurora midi <<<0
[[ ! -e $PREFIX/import-midi ]]
aurora midi <<<1
cmp "$track" "$PREFIX/import-midi"
[[ $(<"$PREFIX/import-name") == "テスト 1.MiDi" ]]
aurora midi "$track"
cmp "$track" "$PREFIX/import-midi"
aurora root
aurora shell
aurora doctor >"$tmp/inactive.log"
grep -q '停止中' "$tmp/inactive.log"
grep -q 'proot-distro  5.test' "$tmp/inactive.log"
if grep -Fq "$PREFIX" "$tmp/inactive.log"; then exit 1; fi
logged 'pd login aurora --isolated --user root'
logged 'pd login aurora --isolated --user aurora'
logged 'pd login aurora --isolated --user aurora -- /bin/bash /opt/aurora/doctor.sh'
aurora net >"$tmp/net.log"
logged 'pd login aurora --isolated --user aurora -- /usr/bin/python3 -I /opt/aurora/netcheck.py'
aurora net --dns
logged 'pd login aurora --isolated --user aurora -- /usr/bin/python3 -I /opt/aurora/netcheck.py --dns'
aurora net --firefox
logged 'pd login aurora --isolated --user aurora -- /usr/bin/python3 -I /opt/aurora/firefox_probe.py'
echo source-dns >desktop/netcheck.py
echo source-firefox >desktop/firefox_probe.py
MOCK_PROBE=dns bash bin/aurora net --dns
MOCK_PROBE=firefox bash bin/aurora net --firefox
logged 'pd login aurora --isolated --user aurora -- /usr/bin/python3 -I - --dns'
logged 'pd login aurora --isolated --user aurora -- /usr/bin/python3 -I -'
expect_failure aurora net --firefox --no-sysvipc
(
    export MOCK_OPTIONS='--isolated --shared-x11 --no-sysvipc'
    aurora net --firefox --no-sysvipc
    logged 'pd login aurora --isolated --user aurora --no-sysvipc -- /usr/bin/python3 -I /opt/aurora/firefox_probe.py --check'
    for target in --desktop --youtube --check; do
        bash bin/aurora net --firefox --no-sysvipc "$target"
        logged "pd login aurora --isolated --user aurora --no-sysvipc -- /usr/bin/python3 -I - $target"
    done
    expect_failure aurora net --dns --no-sysvipc
    expect_failure aurora net --firefox --youtube
    expect_failure aurora net --firefox --no-sysvipc --desktop --youtube
    expect_failure aurora net --firefox --no-sysvipc https://example.com/
)
expect_failure aurora net --dns localhost
expect_failure aurora net --firefox --dns
expect_failure aurora net https://example.com/
for code in 1 124 137; do
    status=0
    MOCK_NET=$code aurora net >"$tmp/net.log" 2>&1 || status=$?
    [[ $status == "$code" ]]
    if (( code != 1 )); then grep -q '時間内' "$tmp/net.log"; fi
done
for bad in 89 193 0x60 -1 foo '90+1' '091' ''; do expect_failure aurora --dpi "$bad"; done
expect_failure aurora --dpi
expect_failure aurora --invalid
expect_failure aurora shell --lite
expect_failure aurora dev install 'other;id'
expect_failure aurora dev install claude codex
expect_failure aurora dev claude --bad-flag
expect_failure aurora dev unknown
expect_failure aurora dev files /
expect_failure aurora dev pair extra
expect_failure aurora dev login https://example.org
expect_failure aurora dev phone https://example.org
MOCK_DEPS=1 expect_failure aurora dev install
if grep -q '/usr/local/bin/aurora-dev' "$PREFIX/log"; then exit 1; fi
aurora dev install
logged 'pd login aurora --isolated --user root -- /bin/bash /opt/aurora/dev-deps.sh'
logged 'pd login aurora --isolated --user aurora -- /usr/local/bin/aurora-dev install'
aurora dev install codex
logged 'pd login aurora --isolated --user aurora -- /usr/local/bin/aurora-dev install codex'
for sub in claude codex cmux tmux doctor verify live files pair mix login status review; do
    aurora dev "$sub"
    logged "pd login aurora --isolated --user aurora -- /usr/local/bin/aurora-dev $sub"
done
for sub in verify live; do
    for tool in claude codex; do
        aurora dev "$sub" "$tool"
        logged "pd login aurora --isolated --user aurora -- /usr/local/bin/aurora-dev $sub $tool"
    done
    expect_failure aurora dev "$sub" cmux
    expect_failure aurora dev "$sub" claude codex
    expect_failure aurora dev "$sub" --yes
done
MOCK_DEV=7 expect_failure aurora dev doctor
MOCK_DEV=139 expect_failure aurora dev verify
grep -Fq 'pkg install proot proot-distro' "$tmp/output"
expect_failure aurora dev verify --accept
(
    auto='pd login aurora --isolated --user aurora -- /usr/bin/python3 -I /opt/aurora/auto.py'
    aurora auto add 'My project' 'fix $(touch unsafe) *'
    printf '%s\0' add 'My project' 'fix $(touch unsafe) *' | cmp - "$PREFIX/add"
    [[ ! -e unsafe ]]
    for op in review cancel retry; do
        aurora auto "$op" 4
        logged "$auto $op 4"
        expect_failure aurora auto "$op" 4 5
    done
    expect_failure aurora auto run
    expect_failure aurora auto start extra
    expect_failure aurora auto telegram-on no-secret-in-arguments
    if grep -Fq 'no-secret-in-arguments' "$PREFIX/log"; then exit 1; fi
    MOCK_AUTO=8 expect_failure aurora auto once
    MOCK_AUTO=2 expect_failure aurora auto once
    grep -Fq 'bash install.sh --dev-only' "$tmp/output"
    MOCK_CHECK=4 expect_failure aurora auto start
    MOCK_CURL=3 expect_failure aurora auto install-hermes
    if grep -Fq -e "$auto run" -e "$auto install-hermes" "$PREFIX/log"; then exit 1; fi
    aurora auto install-hermes
    logged "$auto install-hermes"
    MOCK_EXIT=1 expect_failure aurora auto start
    if grep -Fq 'private' "$tmp/output"; then exit 1; fi
    for op in start hermes; do
        aurora auto "$op" >"$tmp/start"
        grep -Fq 'worker status' "$tmp/start"
        [[ -e $PREFIX/worker ]]
        expect_failure aurora auto start
        expect_failure aurora dev install codex
        expect_failure bash install.sh --dev-only
        aurora auto stop
        flock -xw 3 "$PREFIX/tmp/.aurora-install.lock" true
        [[ ! -e $PREFIX/worker ]]
    done
    logged "$auto check-hermes"
    logged "$auto run-hermes"
    aurora auto boot-on
    boot=$HOME/.termux/boot/50-aurora-auto
    [[ -x $boot ]]
    grep -Fxq "exec $launcher auto start </dev/null >/dev/null 2>&1" "$boot"
    aurora auto boot-off
    [[ ! -e $boot ]]
    echo local >"$boot"
    expect_failure aurora auto boot-on
    expect_failure aurora auto boot-off
    [[ $(<"$boot") == local ]]
    ln -sf "$tmp/unsafe" "$boot"
    expect_failure aurora auto boot-on
    [[ -L $boot && ! -e $tmp/unsafe ]]
    python3 - <<'PY'
import os, pty, subprocess
master, slave = pty.openpty()
try:
    os.write(master, b"12\n4\n16\n17\n0\n")
    subprocess.run(["aurora", "auto"], stdin=slave, stdout=slave, stderr=slave, timeout=5, check=True)
finally:
    os.close(master)
    os.close(slave)
PY
    logged "$auto list"
    logged "$auto telegram-on"
    logged "$auto telegram-off"
)
[[ $(grep -c '^x11 ' "$PREFIX/log" || :) == 0 ]]
socket="$PREFIX/tmp/.X11-unix/X1"
touch "$socket"
expect_failure aurora
[[ -f $socket ]]
rm "$socket"
MOCK_XFAIL=1 expect_failure aurora
MOCK_SESSION=137 expect_failure aurora --manual --dpi 132
grep -F '終了コード 137' "$tmp/output"
grep -F 'aurora --safe --dpi 132' "$tmp/output"
MOCK_SESSION=139 expect_failure aurora --safe
grep -F 'aurora help black' "$tmp/output"
if grep -Fq '次に aurora --safe' "$tmp/output"; then exit 1; fi
if [[ -z ${MOCK_FIFO:-} ]]; then
    python3 -c 'import socket, sys; socket.socket(socket.AF_UNIX).bind(sys.argv[1])' "$socket"
fi
TERMUX_X11_XSTARTUP=unrelated aurora --legacy --bgra --lite --dpi 144
logged 'pa module-aaudio-sink'
if grep -q '^pa module-sles-sink' "$PREFIX/log"; then exit 1; fi
if compgen -G "$PREFIX/tmp/.X11-unix/au.*" >/dev/null; then exit 1; fi
logged 'x11 :1 -nolisten tcp -dpi 144 -legacy-drawing -force-bgra'
logged 'am start --user 0 -n com.termux.x11/com.termux.x11.MainActivity'
[[ $(grep -E '^(desktop ready|am start)' "$PREFIX/log" | head -1) == 'desktop ready' ]]
logged 'pd login aurora --isolated --user aurora --shared-x11 -- /usr/bin/env DISPLAY=:1 AURORA_LITE=1 AURORA_DPI=144 /bin/bash /opt/aurora/start.sh'
[[ ! -e $socket ]]
rm "$PREFIX/switched"
TERMUX__USER_ID=12 aurora --hidpi
logged 'am start --user 12 -n com.termux.x11/com.termux.x11.MainActivity'
rm "$PREFIX/switched"
# Activity Manager may report failure in the text only. Keep the guest
# alive and guide the user to the app without leaking raw Android output.
MOCK_AM=denied aurora >"$tmp/denied.log" 2>&1
grep -Fq 'アプリ一覧から Termux:X11' "$tmp/denied.log"
if grep -q 'private' "$tmp/denied.log"; then exit 1; fi
rm "$PREFIX/denied"
MOCK_AM=foreground aurora >"$tmp/foreground.log" 2>&1
if grep -Fq 'アプリ一覧から Termux:X11' "$tmp/foreground.log"; then exit 1; fi
rm "$PREFIX/switched"
MOCK_SESSION=42 expect_failure aurora
logged 'pd login aurora --isolated --user aurora --shared-x11 -- /usr/bin/env DISPLAY=:1 AURORA_LITE=0 AURORA_DPI=110 /bin/bash /opt/aurora/start.sh'
[[ ! -e $socket && ! -e $PREFIX/switched ]]
# Expire the timer only in a disposable launcher. A late desktop stays
# usable but must not steal focus after the user is told to switch manually.
sed 's/SECONDS + 45/SECONDS + 0/' "$launcher" >"$tmp/timeout.sh"
MOCK_LATE=1 bash "$tmp/timeout.sh" >"$tmp/late.log" 2>&1
grep -q '自動切り替えを見送ります' "$tmp/late.log"
grep -q 'late desktop ready' "$tmp/late.log"
[[ ! -e $socket && ! -e $PREFIX/switched ]]
if compgen -G "$PREFIX/tmp/.X11-unix/aurora-ready.*" >/dev/null; then exit 1; fi
opens=$(grep -c '^am start' "$PREFIX/log")
MOCK_AUDIO=sles aurora --manual >"$tmp/sles.log"
logged 'pa module-sles-sink'
grep -q 'PulseAudio (sles)' "$tmp/sles.log"
MOCK_AUDIO=failed aurora --safe >"$tmp/no-audio.log" 2>&1
grep -q '音なしで起動します' "$tmp/no-audio.log"
if compgen -G "$PREFIX/tmp/.X11-unix/au.*" >/dev/null; then exit 1; fi
aurora --manual --lite --dpi 130
logged 'pd login aurora --isolated --user aurora --shared-x11 -- /usr/bin/env DISPLAY=:1 AURORA_LITE=1 AURORA_DPI=130 /bin/bash /opt/aurora/start.sh'
aurora --legacy --safe --safe --dpi 120
logged 'x11 :1 -nolisten tcp -dpi 120 -legacy-drawing'
logged 'pd login aurora --isolated --user aurora --shared-x11 -- /usr/bin/env DISPLAY=:1 AURORA_LITE=0 AURORA_DPI=120 AURORA_SAFE=1 /bin/bash /opt/aurora/start.sh'
[[ $(grep -c '^am start' "$PREFIX/log") == "$opens" && ! -e $socket ]]
[[ $(grep -c '^pref ' "$PREFIX/log") == 2 ]]
settings='-a android.settings.CAST_SETTINGS'
home='-a android.intent.action.MAIN -c android.intent.category.LAUNCHER com.google.android.apps.chromecast.app'
TERMUX__USER_ID=12 aurora cast >/dev/null
TERMUX__USER_ID=12 aurora cast home >/dev/null
logged "am start --user 12 $settings"
logged "am start --user 12 $home"
expect_failure aurora cast unknown
expect_failure aurora cast home extra
[[ $(grep -c '^am start' "$PREFIX/log") == $((opens+2)) ]]
MOCK_AM=fail expect_failure aurora cast
grep -q 'Smart View' "$tmp/output"
MOCK_AM=error expect_failure aurora cast home
grep -q 'Google Home' "$tmp/output"
# Separate sessions avoid the bridge rate limit. C and Y must be ignored without --android.
mkfifo "$PREFIX/intent-ack"
opens=$(grep -c '^am start' "$PREFIX/log")
MOCK_BRIDGE=xCYT TERMUX__USER_ID=13 aurora --manual >/dev/null
logged "am start --user 13 $settings"
MOCK_BRIDGE=xYCG TERMUX__USER_ID=13 aurora --safe >/dev/null
logged "am start --user 13 $home"
[[ $(grep -c '^am start' "$PREFIX/log") == $((opens+2)) ]]
if compgen -G "$PREFIX/tmp/.X11-unix/aurora.*" >/dev/null; then exit 1; fi
MOCK_BRIDGE=xD TERMUX__USER_ID=12 aurora --manual >/dev/null
logged 'am start --user 12 -a android.intent.action.VIEW -d https://auth.openai.com/codex/device'
expect_failure aurora --android
expect_failure aurora chrome https://example.com
MOCK_BRIDGE=xY TERMUX__USER_ID=12 aurora --safe --android --hidpi >"$tmp/hd.log"
grep -q 'native / nearest' "$tmp/hd.log"
if grep -q 'private' "$tmp/hd.log"; then exit 1; fi
logged 'pref displayResolutionMode:native displayFilteringMode:nearest'
logged 'pref list'
logged 'x11 :1 -nolisten tcp -dpi 144 -legacy-drawing'
logged 'am start --user 12 -a android.intent.action.VIEW -d https://www.youtube.com/ com.android.chrome'
[[ $(grep -c 'android.intent.action.VIEW' "$PREFIX/log") == 2 ]]
if compgen -G "$PREFIX/tmp/.X11-unix/aurora.*" >/dev/null; then exit 1; fi
MOCK_AM=error expect_failure aurora chrome
grep -Fq 'Chrome の起動を確認できません' "$tmp/output"
MOCK_AM=error expect_failure aurora youtube-android
grep -Fq 'Chrome の起動を確認できません' "$tmp/output"
TERMUX__USER_ID=0 aurora chrome
intents=$(grep -c 'android.intent.action.VIEW' "$PREFIX/log")
TERMUX__USER_ID=0 aurora youtube
aurora youtube --compat
logged 'pd login aurora --isolated --user aurora --shared-x11 -- /usr/bin/env DISPLAY=:1 AURORA_LITE=0 AURORA_DPI=144 AURORA_YOUTUBE_COMPAT=1 AURORA_OPEN_YOUTUBE=1 AURORA_SAFE=1 /bin/bash /opt/aurora/start.sh'
expect_failure aurora youtube --no-sysvipc
expect_failure aurora youtube --compat --no-sysvipc
expect_failure aurora --no-sysvipc
expect_failure aurora --safe --no-sysvipc
MOCK_OPTIONS='--isolated --shared-x11 --no-sysvipc' aurora --safe --dpi 144 --no-sysvipc
logged 'pd login aurora --isolated --user aurora --no-sysvipc --shared-x11 -- /usr/bin/env DISPLAY=:1 AURORA_LITE=0 AURORA_DPI=144 AURORA_SAFE=1 /bin/bash /opt/aurora/start.sh'
MOCK_OPTIONS='--isolated --shared-x11 --no-sysvipc' aurora youtube --compat --no-sysvipc
logged 'pd login aurora --isolated --user aurora --no-sysvipc --shared-x11 -- /usr/bin/env DISPLAY=:1 AURORA_LITE=0 AURORA_DPI=144 AURORA_YOUTUBE_COMPAT=1 AURORA_OPEN_YOUTUBE=1 AURORA_SAFE=1 /bin/bash /opt/aurora/start.sh'
expect_failure aurora youtube --compat --android
expect_failure aurora youtube --android
expect_failure aurora --compat
aurora dev
logged 'pd login aurora --isolated --user aurora --shared-x11 -- /usr/bin/env DISPLAY=:1 AURORA_LITE=0 AURORA_DPI=144 AURORA_OPEN_DEV=1 AURORA_SAFE=1 /bin/bash /opt/aurora/start.sh'
[[ $(grep -c 'android.intent.action.VIEW' "$PREFIX/log") == "$intents" ]]
grep -F 'AURORA_OPEN_YOUTUBE=1 AURORA_SAFE=1' "$PREFIX/log" | grep -q 'AURORA_DPI=144'
expect_failure aurora youtube https://example.com
TERMUX__USER_ID=0 aurora youtube-android
logged 'am start --user 0 -a android.intent.action.VIEW -d https://www.google.com/ com.android.chrome'
logged 'am start --user 0 -a android.intent.action.VIEW -d https://www.youtube.com/ com.android.chrome'
aurora --dpi 160 --hidpi --safe
logged 'x11 :1 -nolisten tcp -dpi 160 -legacy-drawing'
MOCK_STAY=1 aurora --dpi 90 &
host_pid=$!
for ((i=0;i<100;i++)); do [[ -s $PREFIX/session ]] && break; sleep 0.05; done
[[ -s $PREFIX/session ]]
expect_failure aurora
expect_failure aurora youtube --compat
grep -Fq "ログアウト" "$tmp/output"
expect_failure aurora dev
grep -Fq 'AI 開発' "$tmp/output"
expect_failure aurora dev install
packages=$(grep -c '^pkg ' "$PREFIX/log")
expect_failure bash install.sh
[[ $(grep -c '^pkg ' "$PREFIX/log") == "$packages" ]]
aurora doctor >"$tmp/live.log" 2>&1
grep -q 'AAudio に接続済み' "$tmp/live.log"
grep -q 'Openbox が動作中' "$tmp/live.log"
grep -q '1080 × 2400' "$tmp/live.log"
MOCK_NO_WM=1 expect_failure aurora doctor
grep -q 'マネージャーを確認できません' "$tmp/output"
# A stale root property may point to an unrelated window with a recycled
# ID. Neither its title nor a partial match on the ID proves a running WM.
MOCK_OWNER_ID=0xa0ff expect_failure aurora doctor
grep -q 'マネージャーを確認できません' "$tmp/output"
MOCK_AUDIO=failed expect_failure aurora doctor
grep -q '音声出力に接続できません' "$tmp/output"
if grep -E 'private|cookie|\.X11-unix|/tmp/' "$tmp/live.log" "$tmp/output"; then exit 1; fi
logged 'pd login aurora --isolated --user aurora --shared-x11 -- /usr/bin/env DISPLAY=:1 /bin/bash /opt/aurora/doctor.sh'
kill -TERM "$host_pid"
status=0
wait "$host_pid" || status=$?
[[ $status == 143 && ! -e $socket ]]
[[ ! -s $PREFIX/tmp/.aurora-display.lock ]]

# Launch in the foreground from Python so Bash does not inherit SIGINT ignored.
# A stalled guest must not keep the launcher, display or locks alive.
rm "$PREFIX/session"
MOCK_STAY=stalled python3 - <<'PY'
import fcntl, os, signal, subprocess, time
from pathlib import Path

prefix = Path(os.environ["PREFIX"])
def await_file(path):
    for _ in range(100):
        if path.exists():
            return
        time.sleep(.05)
    raise AssertionError(f"Timed out waiting for {path}")

out = prefix / "launcher.log"
with out.open("w") as log:
    proc = subprocess.Popen(["aurora"], stdout=log, stderr=log)
    try:
        await_file(prefix / "session")
        proc.send_signal(signal.SIGINT)
        assert proc.wait(timeout=8) == 130
        assert (prefix / "term").exists() and not (prefix / "finished").exists()
        assert not (prefix / "tmp/.X11-unix/X1").exists()
        assert f"ps -p {(prefix / 'session').read_text().strip()}" in out.read_text()
        assert "プロンプト" in out.read_text()
        for name in ("install", "display"):
            with (prefix / f"tmp/.aurora-{name}.lock").open() as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    finally:
        (prefix / "release").touch()
        proc.wait(timeout=5)
        await_file(prefix / "finished")
PY
if grep -Eq '^pd (kill|ps)( |$)' "$PREFIX/log"; then exit 1; fi
if compgen -G "$PREFIX/tmp/.X11-unix/au.*" >/dev/null; then exit 1; fi
[[ ! -e $PREFIX/switched ]]
if compgen -G "$PREFIX/tmp/.X11-unix/aurora-ready.*" >/dev/null; then exit 1; fi
# Enable an existing Play build without package installs. Only substitute the
# build cache key and the guest paths. Use the actual probe and launch wiring.
(
    export MOCK_OPTIONS='--isolated --shared-x11 --no-sysvipc'
    unset PROOT_NO_SECCOMP PD_PROOT_BIN
    cp -r "$src/compat" .
    cp "$src/desktop/browser.py" desktop/
    mkdir -p "$PREFIX/live" "$tmp/applib"
    touch "$PREFIX/live/start.sh" "$tmp/applib/libproot-loader.so"
    cp "$src/desktop/"{model,layout}.py "$PREFIX/live"
    ln -s "$repo/desktop/browser.py" "$PREFIX/new-browser.py"
    echo old >"$PREFIX/live/browser.py"
    printf '#!/bin/bash\necho aarch64\n' >"$PREFIX/bin/uname"
    chmod +x "$PREFIX/bin/uname"
    build="$PREFIX/libexec/aurora-firefox-a179d3e8a4e0-abcde1234567"
    mkdir -p "$build"
    cp /bin/true "$build/proot"
    sed 's|^dest=.*|dest=$PREFIX/libexec/aurora-firefox-a179d3e8a4e0-abcde1234567|' "$src/firefox.sh" >firefox.sh
    record=$PREFIX/libexec/aurora-firefox.conf
    pkgs=$(grep -c '^pkg ' "$PREFIX/log")
    MOCK_NET=76 expect_failure bash firefox.sh --enable
    [[ ! -e $record && $(<"$PREFIX/live/browser.py") == old ]]
    bash firefox.sh --enable
    [[ -f $record && $(grep -c '^pkg ' "$PREFIX/log") == "$pkgs" ]]
    cmp desktop/browser.py "$PREFIX/live/browser.py"
    logged "runtime 1 $build/proot --youtube"
    : >"$PREFIX/log"
    aurora
    logged "runtime 1 $build/proot /opt/aurora/start.sh"
    logged 'pd login aurora --isolated --user aurora --no-sysvipc --shared-x11 -- /usr/bin/env DISPLAY=:1 AURORA_LITE=0 AURORA_DPI=110 AURORA_FIREFOX_COMPAT=1 /bin/bash /opt/aurora/start.sh'
    logged 'am start --user 0 -n com.termux.x11/com.termux.x11.MainActivity'
    rm "$PREFIX/switched"
    aurora youtube
    grep -Fq 'AURORA_OPEN_YOUTUBE=1 AURORA_SAFE=1 AURORA_FIREFOX_COMPAT=1' "$PREFIX/log"
    : >"$PREFIX/log"
    # The graphical developer session needs the same Firefox runtime for login.
    aurora dev
    logged "runtime 1 $build/proot /opt/aurora/start.sh"
    logged 'pd login aurora --isolated --user aurora --no-sysvipc --shared-x11 -- /usr/bin/env DISPLAY=:1 AURORA_LITE=0 AURORA_DPI=144 AURORA_OPEN_DEV=1 AURORA_SAFE=1 AURORA_FIREFOX_COMPAT=1 /bin/bash /opt/aurora/start.sh'
    : >"$PREFIX/log"
    aurora --stock --manual
    aurora shell
    aurora net --firefox
    aurora dev login
    logged 'pd login aurora --isolated --user aurora -- /usr/local/bin/aurora-dev login'
    TEST_VERSION=5.1.107.99 aurora --manual 2>"$tmp/stale"
    grep -Fq '標準版で起動' "$tmp/stale"
    echo changed >>"$tmp/applib/libproot-loader.so"
    aurora --manual 2>"$tmp/stale"
    grep -Fq '標準版で起動' "$tmp/stale"
    echo 'touch "$PREFIX/unsafe"' >"$record"
    aurora --manual 2>"$tmp/stale"
    [[ ! -e $PREFIX/unsafe ]]
    if grep -Eq '^runtime |AURORA_FIREFOX_COMPAT=1' "$PREFIX/log"; then exit 1; fi
)
# Android Chrome is opened only for an explicit request from Termux. The
# Android stub sees a fake address, but it must never reach user-facing output.
(
    export TERMUX__USER_ID=12
    count=$(grep -c '^am start' "$PREFIX/log" || :)
    MOCK_PHONE=bad expect_failure aurora dev phone
    MOCK_PHONE=error expect_failure aurora dev phone
    MOCK_PHONE=ready aurora dev phone >"$tmp/phone" 2>&1
    [[ $(grep -c '^am start' "$PREFIX/log" || :) == "$count" ]]
    echo phone-source >desktop/codex_login.py
    bash bin/aurora dev phone >"$tmp/phone" 2>&1
    logged 'pd login aurora --isolated --user aurora -- /usr/bin/python3 -I - --phone'
    logged 'am start --user 12 -a android.intent.action.VIEW -d https://auth.openai.com/oauth/authorize?state=example&code_challenge=mock com.android.chrome'
    if grep -Eq 'oauth/authorize|code_challenge' "$tmp/phone"; then exit 1; fi
    MOCK_PHONE=cancelled expect_failure aurora dev phone
    MOCK_AM=denied expect_failure aurora dev phone
    if grep -Eq 'private details|oauth/authorize|code_challenge' "$tmp/output"; then exit 1; fi
    MOCK_DEV=1 expect_failure aurora dev phone
    rm -f "$PREFIX/denied"
)
(
    cat >"$PREFIX/bin/app_process" <<'MOCK'
#!/usr/bin/env bash
set -eu
[[ $CLASSPATH == "$PREFIX/libexec/aurora-traffic.dex" && $1 == /system/bin && $2 == AuroraTraffic ]]
echo '1000 30 40'
if [[ ${3:-} != --check ]]; then exec sleep 30; fi
MOCK
    chmod +x "$PREFIX/bin/app_process"
    aurora doctor >"$tmp/traffic"
    grep -Fq 'Termux の送受信量を取得' "$tmp/traffic"
    if grep -Fq '1000 30 40' "$tmp/traffic"; then exit 1; fi
    MOCK_TRAFFIC=yes AURORA_FIREFOX_SPEED=0 aurora --manual >/dev/null
    logged 'traffic received'
    grep -q 'AURORA_FIREFOX_SPEED=0' "$PREFIX/log"
    [[ -z $(find "$PREFIX/tmp/.X11-unix" -name traffic) ]]
    # An older shell without a reader must never block the launcher.
    timeout 12s aurora --manual >/dev/null
    [[ -z $(find "$PREFIX/tmp/.X11-unix" -name traffic) ]]
    echo 'AAAA' >>compat/traffic.dex.b64
    expect_failure bash install.sh --desktop-only
    cp "$src/compat/traffic.dex.b64" compat
    base64 -d <compat/traffic.dex.b64 | cmp - "$PREFIX/libexec/aurora-traffic.dex"
    rm "$PREFIX/bin/app_process"
)
(
    for file in aurora_gpu.py aurora_batch.py aurora_lan.py aurora_compare.py aurora_cluster.py aurora_llm.py aurora_model.py aurora_inference.py aurora_bridge.py aurora_draw.py aurora_sd_model.py aurora_taesd.py aurora_sd_log.py aurora_sd_install.sh; do
        cmp "compat/$file" "$PREFIX/libexec/$file"
    done
    aurora cluster nodes | grep -F '0台'
    expect_failure aurora cluster compare
    grep -Fq '子機を1台以上' "$tmp/output"
    expect_failure aurora cluster remove 2
    expect_failure aurora cluster remove 0
    expect_failure aurora cluster pair 127.0.0.1
    expect_failure aurora cluster worker 0.0.0.0
    expect_failure aurora cluster nodes --reset
    cat >"$PREFIX/libexec/aurora_gpu.py" <<'MOCK'
class GPUError(RuntimeError):
    pass
def probe():
    return dict(gpu="DemoGPU", vendor="Demo", gl="OpenGL ES 3.2")
def benchmark(seconds, progress):
    return dict(probe(), gflops=100., first=110., last=90., peak=120.,
                seconds=seconds, size=512, samples=seconds)
MOCK
    aurora cluster probe | grep -F 'DemoGPU'
    aurora cluster bench | grep -F '平均 100.00 GFLOPS'
    aurora cluster bench 30 | grep -F '30.0 秒'
    aurora cluster history | grep -F '5.0 秒'
    expect_failure aurora cluster bench 0
    expect_failure aurora cluster _serve "$tmp"
    MOCK_CLUSTER=yes aurora cluster --manual
    logged 'gpu received'
    grep -q 'AURORA_OPEN_CLUSTER=1' "$PREFIX/log"
    [[ -z $(find "$PREFIX/tmp/.X11-unix" -name request -o -name reply) ]]
)
(
    expect_failure aurora llm _serve "$tmp"
    expect_failure aurora llm setup bad
    expect_failure aurora llm status --gpu
    expect_failure aurora llm chat --host
    expect_failure aurora llm status
    grep -Fq 'aurora llm setup' "$tmp/output"
    expect_failure aurora world _serve "$tmp"
    MOCK_QWEN=yes aurora world --manual
    logged 'qwen received'
    grep -q 'AURORA_OPEN_WORLD=1' "$PREFIX/log"
    [[ -z $(find "$PREFIX/tmp/.X11-unix" -name qwen-in -o -name qwen-out) ]]
    MOCK_QWEN=yes aurora llm --manual
    logged 'qwen received'
    grep -q 'AURORA_OPEN_QWEN=1' "$PREFIX/log"
    [[ -z $(find "$PREFIX/tmp/.X11-unix" -name qwen-in -o -name qwen-out) ]]
    expect_failure aurora llm setup
    logged 'pkg install -y python llama-cpp'
)
(
    expect_failure aurora draw _serve "$tmp"
    expect_failure aurora draw setup --fast
    grep -Fq 'aurora draw setup' "$tmp/output"
    expect_failure aurora draw generate --fast 'lake'
    expect_failure aurora draw bench --fast
    expect_failure aurora draw setup bad
    expect_failure aurora draw setup --gpu bad
    expect_failure aurora draw status --gpu
    expect_failure aurora draw bench --gpu
    expect_failure aurora draw bench --preview --preview
    expect_failure aurora draw generate --gpu
    expect_failure aurora draw generate --backend vulkan0
    expect_failure aurora draw generate --gpu --preview 'lake'
    expect_failure aurora draw bench --preview
    grep -Fq 'aurora draw setup' "$tmp/output"
    expect_failure aurora draw generate
    expect_failure aurora draw status
    grep -Fq 'aurora draw setup' "$tmp/output"
    expect_failure aurora draw generate '$(touch INJECTION)'
    [[ ! -e INJECTION ]]
    MOCK_DRAW=yes aurora draw --manual
    logged 'draw received'
    grep -q 'AURORA_OPEN_DRAW=1' "$PREFIX/log"
    [[ -z $(find "$PREFIX/tmp/.X11-unix" -name 'draw-*') ]]
)
echo 'unrelated' >"$PREFIX/owner"
expect_failure aurora
expect_failure bash install.sh
[[ $(<"$PREFIX/owner") == unrelated ]]
# No Android SDK is required for the counter API tests.
if java --list-modules 2>/dev/null | grep '^jdk.compiler@' >/dev/null; then
    bash "$src/tests/traffic.sh"
fi
printf 'Host tests passed.\n'
