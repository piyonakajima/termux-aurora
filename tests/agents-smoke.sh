#!/bin/bash
# Disposable Debian ARM64 container. No account or model requests.
set -euo pipefail
[[ -f /.dockerenv && ! -e /etc/aurora-termux-v1 ]] || exit 2
export DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8
echo aurora-termux-v1 >/etc/aurora-termux-v1
apt-get -qq update
apt-get -y -qq --no-install-recommends install ca-certificates curl git openssh-client tmux ripgrep \
    python3 gcc make binutils libc6-dev libtalloc-dev pkg-config gawk uthash-dev

# Pin upstream PRoot v5.5.0 for the Linux/glibc runner. Debian's older
# build crashed even on /bin/bash on ARM64. The phone uses Termux's package.
src=$(mktemp -d)
git -C "$src" init -q
revision=25dc6a3134891f98a79f57ce1c2c1b23ff15cad1
git -C "$src" fetch --depth=1 https://github.com/proot-me/proot.git "$revision"
git -C "$src" checkout --detach FETCH_HEAD
test "$(git -C "$src" rev-parse HEAD)" = "$revision"
make -C "$src/src" -j2 WITHOUT_PYTHON=1 HAS_LOADER_32BIT= install
/usr/local/bin/proot --version
useradd --create-home --shell /bin/bash aurora
cd /home/aurora
install -m 755 /src/desktop/dev.sh /usr/local/bin/aurora-dev
run_guest() {
    runuser -u aurora -- env -i HOME=/home/aurora LANG=C.UTF-8 PATH=/usr/local/bin:/usr/bin:/bin \
        timeout -k 5s "$1" /usr/local/bin/proot -r / -w /home/aurora "${@:2}"
}
install -Dm644 -t /opt/aurora /src/desktop/{agent_probe,agent_live,codex_files,project_files,team}.py
getconf PAGESIZE
run_guest 15s /bin/bash -ec 'echo "PRoot ready ($(uname -m))"; test "$EUID" != 0; test -w "$HOME"'
apt-get -y -qq --no-install-recommends install xvfb xauth xdotool openbox \
    dbus-daemon firefox-esr fontconfig fonts-dejavu-core fonts-noto-cjk libavcodec61 scrot \
    python3-gi gir1.2-gdkpixbuf-2.0 gir1.2-gtk-3.0 libpulse0
install -m 755 /src/desktop/piyo-band-player /opt/aurora/piyo-band-player
/opt/aurora/piyo-band-player --provision
run_guest 35s /opt/aurora/piyo-band-player --check
bash /src/tests/firefox.sh
bash /src/tests/play-loader.sh
bash /src/tests/termux-firefox.sh
bash /src/desktop/dev-deps.sh
run_guest 220s /usr/local/bin/aurora-dev install
run_guest 75s /usr/local/bin/aurora-dev doctor
# The test user has never logged in.
status=0
run_guest 20s /usr/local/bin/aurora-dev status || status=$?
[[ $status == 1 ]]
# Exercise the installed app server's local browser handoff. Never visit the
# generated URL, print the response, or give the server a real account.
run_guest 45s /usr/bin/python3 -I - <<'PY'
import os
from pathlib import Path
import sys
import tempfile
import time
from urllib.parse import urlsplit

sys.path.insert(0, "/src/desktop")
from codex_login import Login

with tempfile.TemporaryDirectory(prefix=".login-", dir=Path.home()) as home:
    Path(home, ".codex").mkdir(mode=0o700)
    browser = Path(home, "browser")
    browser.write_text('#!/bin/sh\ntouch "$HOME/unexpected-browser"\n')
    browser.chmod(0o700)
    env = dict(os.environ, HOME=home, CODEX_HOME=f"{home}/.codex", BROWSER=str(browser),
               PATH=f"{Path.home()}/.local/bin:{os.environ['PATH']}")
    phase = "start"
    try:
        login = Login(env)
        try:
            deadline = time.monotonic() + 30
            while not login.url:
                if login.poll() is not None or time.monotonic() >= deadline:
                    raise RuntimeError()
                time.sleep(.1)
            address = urlsplit(login.url)
            if (address.scheme, address.netloc, address.path) != ("https", "auth.openai.com", "/oauth/authorize"):
                raise RuntimeError()
            phase = "cancel"
            login.cancel()
            deadline = time.monotonic() + 8
            while (result := login.poll()) is None and time.monotonic() < deadline:
                time.sleep(.1)
            if result is not False:
                raise RuntimeError()
        finally:
            login.close()
    except Exception:
        raise SystemExit(f"Codex browser handoff failed at {phase}") from None
    if Path(home, "unexpected-browser").exists():
        raise SystemExit("Codex attempted to open the system browser")
print("Codex browser handoff and cancellation passed without signing in.")
PY
# Test the checkout login path under PRoot with a real client, but no browser
# or account. Closing the pipe must promptly cancel the pending login.
set +e
run_guest 55s /usr/bin/python3 -I - --phone </src/desktop/codex_login.py |
    ( IFS= read -r -t 50 address && [[ $address == 'https://auth.openai.com/oauth/authorize?'?* ]] )
phone_status=("${PIPESTATUS[@]}")
set -e
[[ ${phone_status[*]} == '1 0' ]]
echo 'Phone login produced the expected request and stopped when the reader left.'
# Validate the installed clients' actual flags without starting a model request.
run_guest 30s /bin/bash -ec '
    export PATH=$HOME/.local/bin:$PATH
    # --max-turns is accepted in print mode but hidden from the help text.
    claude -p --max-turns 3 --help > claude-help
    codex --help > codex-interactive
    grep -q -- "--no-daemon" codex-interactive
    codex login --help | grep -- "--device-auth"
    codex --no-daemon --sandbox read-only --help >/dev/null
    codex exec --help > codex-help
    for opt in --restricted --tools --output-format --no-session-persistence; do
        grep -q -- "$opt" claude-help || { echo "Claude missing $opt"; exit 1; }
    done
    for opt in --ephemeral --ignore-user-config --skip-git-repo-check --sandbox --output-last-message; do
        grep -q -- "$opt" codex-help || { echo "Codex missing $opt"; exit 1; }
    done
'
# Never accept a crash or partial startup. A nested namespace refusal is
# reported explicitly in the Docker job, with no relaxation of the sandbox.
status=0
run_guest 130s /usr/local/bin/aurora-dev verify >check.log || status=$?
cat check.log
grep -q '^codex files  OK' check.log
if [[ $status == 3 ]] && grep -Eq '^codex sandbox  NG  (OS が|マウントを)' check.log; then
    echo "::warning::Codex project read passed. The separate command sandbox is unavailable inside Docker."
elif (( status != 0 )); then
    exit "$status"
fi

# Exercise the same Debian Firefox on Linux ARM64 under PRoot, not just the
# x86 desktop without PRoot. The content and video are served over loopback.
run_guest 95s /usr/bin/python3 -I /src/desktop/firefox_probe.py
runuser -u aurora -- env -i HOME=/home/aurora LANG=C.UTF-8 PATH=/usr/local/bin:/usr/bin:/bin \
    timeout -k 5s 110s xvfb-run -a -s '-screen 0 1080x1400x24' \
    dbus-run-session -- bash /src/tests/firefox-arm64.sh
