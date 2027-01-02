#!/bin/bash
# Only for disposable trixie containers. Mount the checkout read-only at /src.
set -euo pipefail
[[ -f /.dockerenv && ! -e /opt/aurora && -f /src/desktop/provision.sh ]] || exit 2
cp -R /src/desktop/. /mnt/
echo aurora-termux-v1 >/etc/aurora-termux-v1
bash /mnt/provision.sh
test -s "/opt/aurora/PiyoBand-Player-0.1.0-Linux-$(uname -m).zip"
runuser -u aurora -- /opt/aurora/piyo-band-player --check
rm -f /opt/aurora/auto*.py
bash /mnt/provision.sh --dev-only | grep -Fx aurora-dev-ready
for file in auto.py auto_codex.py auto_hermes.py auto_telegram.py; do cmp "/mnt/$file" "/opt/aurora/$file"; done
runuser -u aurora -- /usr/bin/python3 -I /opt/aurora/auto.py status | grep -F 停止中
rm -f /opt/aurora/{cluster_client.py,cluster_compare.py,cluster.py,icons/cluster.svg,qwen.py,qwen_client.py,icons/qwen.svg,prompt_client.py,draw_client.py,draw.py,icons/draw.svg,world.py,world_state.py,icons/world.svg,piyo-band-player,icons/piyoband.svg}
bash /mnt/provision.sh --desktop-only | grep -Fx aurora-desktop-ready
for file in traffic.py browser.py cluster_client.py cluster_compare.py cluster.py icons/cluster.svg qwen_client.py qwen.py icons/qwen.svg prompt_client.py draw_client.py draw.py icons/draw.svg world.py world_state.py icons/world.svg piyo-band-player icons/piyoband.svg model.py popover.py recovery.py shell.py; do
    cmp "/mnt/$file" "/opt/aurora/$file"
done
apt-get install -y --no-install-recommends xvfb xdotool scrot x11-xserver-utils ffmpeg pulseaudio libegl1 libgles2 libgl1-mesa-dri openssl
cd /src
/usr/bin/python3 tests/check.py
/usr/bin/python3 -m unittest discover -s tests -p "test_*.py"
runuser -u aurora -- bash /src/tests/upgrade.sh
runuser -u aurora -- bash /src/tests/dev.sh
runuser -u aurora -- bash /src/tests/x11.sh draw
runuser -u aurora -- bash /src/tests/x11.sh qwen
runuser -u aurora -- bash /src/tests/x11.sh cluster
runuser -u aurora -- bash /src/tests/x11.sh dev
runuser -u aurora -- bash /src/tests/sound.sh
runuser -u aurora -- bash /src/tests/x11.sh firefox
runuser -u aurora -- bash /src/tests/x11.sh
runuser -u aurora -- bash /src/tests/x11.sh small
runuser -u aurora -- bash /src/tests/x11.sh hidpi
runuser -u aurora -- bash /src/tests/x11.sh safe
runuser -u aurora -- bash /src/tests/x11.sh fold
runuser -u aurora -- bash /src/tests/x11.sh stalled-wm
runuser -u aurora -- bash /src/tests/x11.sh stalled-gdk
runuser -u aurora -- bash /src/tests/x11.sh stalled-panel
