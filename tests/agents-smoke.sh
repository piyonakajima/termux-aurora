#!/bin/bash
# Run only in a disposable Debian container. No account or model requests.
set -euo pipefail
[[ -f /.dockerenv && ! -e /etc/aurora-termux-v1 ]] || exit 2
export DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8
echo aurora-termux-v1 >/etc/aurora-termux-v1
apt-get -qq update
apt-get -y -qq --no-install-recommends install ca-certificates git openssh-client tmux ripgrep proot
bash /src/desktop/dev-deps.sh
useradd --create-home --shell /bin/bash aurora
install -m 755 /src/desktop/dev.sh /usr/local/bin/aurora-dev
cd /home/aurora
runuser -u aurora -- env -i HOME=/home/aurora LANG=C.UTF-8 PATH=/usr/local/bin:/usr/bin:/bin bash -e <<'USER'
uname -m
aurora-dev install
aurora-dev doctor
# A PRoot process on Linux is still different from the Android kernel.
echo 'Debian PRoot'
timeout -k 3s 90s proot -r / -w /home/aurora /usr/local/bin/aurora-dev doctor
USER
