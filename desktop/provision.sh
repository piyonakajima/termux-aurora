#!/bin/bash
# Run by install.sh inside a dedicated Debian container.
set -euo pipefail
[[ $(id -u) == 0 && -f /mnt/shell.py && -f /etc/aurora-termux-v1 ]] ||
    { echo 'Termux で bash install.sh を実行してください。' >&2; exit 1; }
grep -qx 'VERSION_CODENAME=trixie' /etc/os-release || { echo 'Debian 13 が必要です。'; exit 1; }
# Keep the desktop usable if an optional package server is unavailable.
# A later click on the Dock retries in the unprivileged user's own cache.
install_player() {
    install -m 755 /mnt/piyo-band-player "$1/piyo-band-player"
    if ! /usr/bin/python3 -I "$1/piyo-band-player" --provision; then
        echo 'Piyo Band の取得は保留中です。接続を確認して Dock から再試行してください。' >&2
    fi
}
# Update the launcher modules without apt/npm or changing Firefox profiles.
if [[ ${1:-} == --dev-only || ${1:-} == --desktop-only ]]; then
    cd /opt/aurora
    [[ ! -L /opt/aurora && -f start.sh && -f agents.py && -f dev.sh &&
       $(readlink /usr/local/bin/aurora-dev) == /opt/aurora/dev.sh ]] ||
        { echo '先に bash install.sh を実行してください。' >&2; exit 1; }
    command -v tmux >/dev/null && command -v xterm >/dev/null || exit 1
    stage=$(mktemp -d .update.XXXXXXXX)
    trap 'rm -rf -- "$stage"' EXIT
    if [[ $1 == --desktop-only ]]; then
        files=(traffic.py browser.py cluster_client.py cluster_compare.py cluster.py prompt_client.py qwen_client.py qwen.py draw_client.py draw.py world_state.py world.py model.py popover.py recovery.py shell.py)
        [[ -d icons && ! -L icons ]] || exit 1
        install -m 644 /mnt/icons/cluster.svg "$stage/cluster.svg"
        install -m 644 /mnt/icons/qwen.svg "$stage/qwen.svg"
        install -m 644 /mnt/icons/draw.svg "$stage/draw.svg"
        install -m 644 /mnt/icons/world.svg "$stage/world.svg"
        install -m 644 /mnt/icons/piyoband.svg "$stage/piyoband.svg"
        install_player "$stage"
        marker=aurora-desktop-ready
    else
        files=(team.py browser.py codex_login.py dev.sh agents.py project_files.py codex_files.py auto_codex.py auto_hermes.py auto_telegram.py auto.py)
        marker=aurora-dev-ready
    fi
    install -m 644 -t "$stage" "${files[@]/#//mnt/}"
    if [[ -f $stage/dev.sh ]]; then
        chmod 755 "$stage/dev.sh"
        bash -n "$stage/dev.sh"
    fi
    python3 -B - "$stage" <<'PYDEV'
import sys
from pathlib import Path
import tkinter, layout
for src in Path(sys.argv[1]).glob("*.py"):
    compile(src.read_bytes(), src.name, "exec")
PYDEV
    # Publish dependencies first. Each rename stays on this filesystem.
    if [[ -f $stage/piyoband.svg ]]; then
        for archive in "$stage"/PiyoBand-Player-*.zip; do
            if [[ -f $archive ]]; then mv -fT -- "$archive" "${archive##*/}"; fi
        done
        mv -fT -- "$stage/piyoband.svg" icons/piyoband.svg
        mv -fT -- "$stage/piyo-band-player" piyo-band-player
    fi
    if [[ -f $stage/world.svg ]]; then mv -fT -- "$stage/world.svg" icons/world.svg; fi
    if [[ -f $stage/draw.svg ]]; then mv -fT -- "$stage/draw.svg" icons/draw.svg; fi
    if [[ -f $stage/qwen.svg ]]; then mv -fT -- "$stage/qwen.svg" icons/qwen.svg; fi
    if [[ -f $stage/cluster.svg ]]; then mv -fT -- "$stage/cluster.svg" icons/cluster.svg; fi
    for file in "${files[@]}"; do mv -fT -- "$stage/$file" "$file"; done
    echo "$marker"
    exit 0
fi
export DEBIAN_FRONTEND=noninteractive
export LANG=C.UTF-8
apt-get -o Acquire::Retries=3 update
apt-get -o Acquire::Retries=3 install -y --no-install-recommends \
    ca-certificates passwd dbus-x11 dbus-daemon locales tzdata \
    fontconfig fonts-noto-core fonts-noto-cjk fonts-ipafont-gothic fonts-dejavu-core fonts-liberation \
    adwaita-icon-theme librsvg2-common python3 python3-gi gir1.2-gtk-3.0 gir1.2-wnck-3.0 \
    x11-utils x11-xserver-utils xfwm4 xfconf xfce4-settings xfce4-terminal xfce4-taskmanager xfce4-appfinder \
    thunar gvfs tumbler mousepad ristretto firefox-esr openbox python3-tk python3-xlib xterm links2 \
    libavcodec61 libpulse0 pulseaudio-utils git openssh-client ripgrep tmux
if ! locale -a | grep -ix 'ja_JP.utf8' >/dev/null; then
    localedef -i ja_JP -f UTF-8 ja_JP.UTF-8
fi
if ! id aurora >/dev/null 2>&1; then
    useradd --create-home --shell /bin/bash --user-group aurora
fi
install -d -m 1777 /tmp/.X11-unix
dbus-uuidgen --ensure
apt-get clean

# Begin desktop transaction. Keep both renames on the same filesystem.
live=/opt/aurora
share=/usr/share
entry=/usr/local/bin/aurora-dev
if [[ ( -e $entry || -L $entry ) && $(readlink -- "$entry" || :) != "$live/dev.sh" ]]; then
    echo "$entry は別のファイルです。上書きせずに終了します。" >&2
    exit 1
fi
if [[ -L $live || ( -e $live && ! ( -f $live/shell.py && -f $live/start.sh && -f $live/doctor.sh ) ) ]]; then
    echo '/opt/aurora を確認できません。上書きせずに終了します。' >&2
    exit 1
fi
stage=$(mktemp -d /opt/.aurora.XXXXXXXX)
next=$stage/next
cleanup() {
    cd /
    if [[ -d $stage/old && -d $next ]]; then
        if [[ -e $live || -L $live ]] || ! mv -T -- "$stage/old" "$live"; then
            echo "以前の Aurora を $stage/old に保管しました。" >&2
            return 1
        fi
    fi
    rm -rf -- "$stage"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM HUP

# Build and check the new code before loading anything from the old directory.
cd /mnt
install -d -m 755 "$next"
for folder in icons theme folders; do
    install -d "$next/$folder"
    find "$folder" -maxdepth 1 -type f \( -name '*.py' -o -name '*.svg' -o -name '*.css' \) \
        -exec install -m 644 -t "$next/$folder" {} +
done
install -m 644 -t "$next" ./*.py ./*.css ./*.svg openbox.xml start.html links.html
install -m 755 -t "$next" start.sh session.sh doctor.sh dev.sh dev-deps.sh
install_player "$next"
cd "$next"
python3 theme/build.py "$stage/share/themes/Aurora"
python3 theme/openbox.py "$stage/share/themes/Aurora/openbox-3"
python3 folders/build.py "$stage/share/icons/Aurora"
env -u DISPLAY -u PULSE_SERVER bash "$next/doctor.sh" "$stage/share"
cd /

# Keep local additions. Never follow a custom link into an unrelated theme.
if [[ -d $live ]]; then cp -an -- "$live/." "$next/"; fi
python3 -I - "$stage/share" "$share" <<'PY'
from pathlib import Path
import shutil
import sys
source, target = map(Path, sys.argv[1:])
for item in sorted(source.rglob("*")):
    dest = target / item.relative_to(source)
    if dest.is_symlink():
        raise SystemExit(f"{dest} はリンクのため変更しません。")
    if item.is_dir():
        dest.mkdir(exist_ok=True)
    elif not dest.exists():
        shutil.copyfile(item, dest)
    elif not dest.is_file():
        raise SystemExit(f"{dest} は通常ファイルではありません。")
PY
mkdir -p /usr/local/bin
if [[ ! -L $entry ]]; then ln -s "$live/dev.sh" "$entry"; fi
if [[ -d $live ]]; then mv -T -- "$live" "$stage/old"; fi
mv -T -- "$next" "$live"
