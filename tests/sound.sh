#!/bin/bash
# Exercise the launcher audio setup with a virtual output instead of Android.
set -euo pipefail
export PREFIX
PREFIX=$(mktemp -d)
mkdir -p "$PREFIX/tmp/.X11-unix" "$PREFIX/bin"
cd "$HOME"
audio_dir= audio_pid= guest_options=()
source <(sed -n '/^running_job() {/,/^stop_session() {/ { /^stop_session() {/!p; }' /src/bin/aurora)
trap 'stop_audio; rm -rf -- "$PREFIX"' EXIT
cat >"$PREFIX/bin/pulseaudio" <<'SH'
#!/bin/bash
set -eu
args=()
for arg; do
    case $arg in
        "module-aaudio-sink sink_name=aurora") args+=("module-null-sink sink_name=aurora") ;;
        *) args+=("$arg") ;;
    esac
done
exec /usr/bin/pulseaudio "${args[@]}"
SH
chmod +x "$PREFIX/bin/pulseaudio"
export PATH="$PREFIX/bin:$PATH"
start_audio
# Mirror --shared-x11. The client sees a different path from the server.
link=/tmp/.X11-unix/${audio_dir##*/}
ln -s "$audio_dir" "$link"
trap 'rm -f -- "$link"; stop_audio; rm -rf -- "$PREFIX"' EXIT
env "${guest_options[@]}" bash /src/tests/piyo-gui.sh
env "${guest_options[@]}" bash /src/tests/x11.sh youtube
