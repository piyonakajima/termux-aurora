#!/bin/bash
# Run by install.sh inside a dedicated Debian container.
set -euo pipefail
[[ $(id -u) == 0 && -f /mnt/shell.py && -f /etc/aurora-termux-v1 ]] ||
    { echo 'Termux で bash install.sh を実行してください。' >&2; exit 1; }
grep -qx 'VERSION_CODENAME=trixie' /etc/os-release || { echo 'Debian 13 が必要です。'; exit 1; }
export DEBIAN_FRONTEND=noninteractive
export LANG=C.UTF-8
apt-get -o Acquire::Retries=3 update
apt-get -o Acquire::Retries=3 install -y --no-install-recommends \
    ca-certificates passwd dbus-x11 dbus-daemon locales tzdata \
    fonts-noto-core fonts-noto-cjk fonts-dejavu-core fonts-liberation \
    adwaita-icon-theme librsvg2-common python3 python3-gi gir1.2-gtk-3.0 gir1.2-wnck-3.0 \
    x11-utils x11-xserver-utils xfwm4 xfconf xfce4-settings xfce4-terminal xfce4-taskmanager xfce4-appfinder \
    thunar gvfs tumbler mousepad ristretto firefox-esr openbox python3-tk python3-xlib xterm links2 \
    libavcodec61 libpulse0 pulseaudio-utils
if ! locale -a | grep -ix 'ja_JP.utf8' >/dev/null; then
    localedef -i ja_JP -f UTF-8 ja_JP.UTF-8
fi
if ! id aurora >/dev/null 2>&1; then
    useradd --create-home --shell /bin/bash --user-group aurora
fi
install -d /opt/aurora
install -d -m 1777 /tmp/.X11-unix
# Copy only the versioned desktop code. Never copy the Git checkout or a home directory.
cd /mnt
for folder in icons theme folders; do
    install -d "/opt/aurora/$folder"
    find "$folder" -maxdepth 1 -type f \( -name '*.py' -o -name '*.svg' -o -name '*.css' \) \
        -exec install -m 644 -t "/opt/aurora/$folder" {} +
done
install -m 644 -t /opt/aurora ./*.py ./*.css ./*.svg openbox.xml start.html
install -m 755 -t /opt/aurora start.sh session.sh doctor.sh
cd /opt/aurora
python3 theme/build.py /usr/share/themes/Aurora
python3 theme/openbox.py /usr/share/themes/Aurora/openbox-3
python3 folders/build.py /usr/share/icons/Aurora
dbus-uuidgen --ensure
bash /opt/aurora/doctor.sh
apt-get clean
