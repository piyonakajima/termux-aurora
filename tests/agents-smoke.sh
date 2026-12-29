#!/bin/bash
# Disposable Debian ARM64 container. No account or model requests.
set -euo pipefail
[[ -f /.dockerenv && ! -e /etc/aurora-termux-v1 ]] || exit 2
export DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8
echo aurora-termux-v1 >/etc/aurora-termux-v1
apt-get -qq update
apt-get -y -qq --no-install-recommends install ca-certificates git openssh-client tmux ripgrep \
    python3 curl unzip gcc make binutils libc6-dev libtalloc-dev pkg-config gawk

# Match the Termux source archive and digest, using an ARM64 Linux build
# (glibc, no Android shmem). Do not deploy this binary to Android.
# https://github.com/termux/termux-packages/blob/master/packages/proot/build.sh
version=5.1.107.106
digest=e2c0731f03a8b8812217dd51a08e3cb88586ce96d461d1fd2789050509403cda
cd "$(mktemp -d)"
curl --retry 3 --max-time 60 -fsSL "https://github.com/termux/proot/archive/v$version.zip" -o source.zip
echo "$digest  source.zip" | sha256sum -c -
unzip -q source.zip
CPPFLAGS="-DVERSION=\\\"$version\\\"" make -C "proot-$version/src" -j2 HAS_LOADER_32BIT= \
    PROOT_UNBUNDLE_LOADER=/usr/local/libexec/proot install
/usr/local/bin/proot --version
useradd --create-home --shell /bin/bash aurora
cd /home/aurora
install -m 755 /src/desktop/dev.sh /usr/local/bin/aurora-dev
run_guest() {
    runuser -u aurora -- env -i HOME=/home/aurora LANG=C.UTF-8 PATH=/usr/local/bin:/usr/bin:/bin \
        timeout -k 5s "$1" /usr/local/bin/proot -r / -w /home/aurora "${@:2}"
}
# Failure to start Bash must fail CI before the node/npm install.
run_guest 15s /bin/bash -ec 'echo "PRoot ready ($(uname -m))"; test "$EUID" != 0; test -w "$HOME"'
bash /src/desktop/dev-deps.sh
run_guest 220s /usr/local/bin/aurora-dev install
run_guest 75s /usr/local/bin/aurora-dev doctor
run_guest 80s /usr/bin/python3 /src/desktop/agent_probe.py
