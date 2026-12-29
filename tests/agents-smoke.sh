#!/bin/bash
# Disposable Debian ARM64 container. No account or model requests.
set -euo pipefail
[[ -f /.dockerenv && ! -e /etc/aurora-termux-v1 ]] || exit 2
export DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8
echo aurora-termux-v1 >/etc/aurora-termux-v1
apt-get -qq update
apt-get -y -qq --no-install-recommends install ca-certificates git openssh-client tmux ripgrep \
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
install -Dm644 /src/desktop/agent_probe.py /opt/aurora/agent_probe.py
getconf PAGESIZE
run_guest 15s /bin/bash -ec 'echo "PRoot ready ($(uname -m))"; test "$EUID" != 0; test -w "$HOME"'
bash /src/desktop/dev-deps.sh
run_guest 220s /usr/local/bin/aurora-dev install
run_guest 75s /usr/local/bin/aurora-dev doctor
if ! run_guest 80s /usr/local/bin/aurora-dev verify; then
    # Only this disposable CI container gets terminal diagnostics. No user
    # account, home, repository or credentials are passed to the CLI.
    run_guest 35s /usr/bin/python3 -I - <<'PY'
import re
import sys
sys.path.insert(0, '/opt/aurora')
import agent_probe
last = b''
detect = agent_probe.screen
def capture(tool, data):
    global last
    last = data
    return detect(tool, data)
agent_probe.screen = capture
if not agent_probe.probe('claude')[0]:
    text = agent_probe.ANSI.sub(b'', last).decode(errors="replace")
    print(re.sub(r'https?://\S+|[\w-]{24,}', '[omitted]', text)[-1200:].encode('ascii','ignore'))
PY
    exit 1
fi
