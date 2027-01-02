#!/bin/bash
# Run the actual deployment steps in a temporary tree, without apt or root.
set -euo pipefail
src=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
t=$(mktemp -d)
trap 'rm -rf -- "$t"' EXIT
mkdir -p "$t"/{opt,mnt,usr/share,bin}
cp -R "$src/desktop/." "$t/mnt/"
# Exercise the same installer function without any network requests.
cat >"$t/mnt/piyo-band-player" <<'PY'
from pathlib import Path
import sys
assert sys.argv[1:] == ["--provision"]
Path(__file__).with_name("PiyoBand-Player-test.zip").write_bytes(b"offline test")
PY
{
    echo 'set -euo pipefail'
    sed -n '/^install_player() {/,/^}/p' "$src/desktop/provision.sh" | sed "s|/mnt/|$t/mnt/|g"
    sed -n '/^# Begin desktop transaction/,$p' "$src/desktop/provision.sh" |
        sed -e "s|/opt/|$t/opt/|g" -e "s|/usr/share|$t/usr/share|g" -e "s|/usr/local/bin|$t/usr/local/bin|g" -e "s|^cd /mnt|cd \"$t/mnt\"|"
} >"$t/install"
cat >"$t/mnt/doctor.sh" <<'SH'
set -eu
[[ $PWD == */next && -s $1/themes/Aurora/gtk-3.0/gtk.css && -s $1/icons/Aurora/index.theme ]]
[[ ${FAIL_DOCTOR:-0} == 0 ]]
SH
cat >"$t/bin/mv" <<'SH'
#!/bin/bash
if [[ $* == *'/next '* ]]; then exit 1; fi
exec /bin/mv "$@"
SH
chmod +x "$t/bin/mv"

live=$t/opt/aurora
mkdir "$live"
echo other >"$live/untouched"
if bash "$t/install" 2>/dev/null; then exit 1; fi
[[ $(<"$live/untouched") == other ]]
mv "$live" "$t/foreign"

bash "$t/install"
[[ -x $live/piyo-band-player && -s $live/PiyoBand-Player-test.zip && -s $live/icons/piyoband.svg ]]
[[ -x $t/usr/local/bin/aurora-dev && $(readlink "$t/usr/local/bin/aurora-dev") == "$live/dev.sh" ]]
echo custom >"$live/icons/local.svg"
css=$t/usr/share/themes/Aurora/gtk-3.0/gtk.css
echo custom >"$css"
echo '# upgrade' >>"$t/mnt/shell.py"
if FAIL_DOCTOR=1 bash "$t/install"; then exit 1; fi
cmp "$src/desktop/shell.py" "$live/shell.py"
if PATH="$t/bin:$PATH" bash "$t/install"; then exit 1; fi
cmp "$src/desktop/shell.py" "$live/shell.py"

bash "$t/install"
cmp "$t/mnt/shell.py" "$live/shell.py"
[[ $(<"$live/icons/local.svg") == custom && $(<"$css") == custom ]]
! compgen -G "$t/opt/.aurora.*" >/dev/null || exit 1
echo 'Desktop upgrade and rollback OK'
