#!/usr/bin/env bash
# Run on a disposable Ubuntu 24.04 GitHub runner only. The test downloads ~1.8 GB.
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && $(uname -sm) == 'Linux x86_64' ]] || exit 2
cd "$(dirname -- "${BASH_SOURCE[0]}")/.."
temp=$(mktemp -d)
trap 'rm -rf -- "$temp"' EXIT
export HOME=$temp/home PREFIX=$temp/prefix
mkdir -m 700 "$HOME"
url=https://github.com/leejet/stable-diffusion.cpp/releases/download/master-1352-400a530/sd-master-400a530-bin-Linux-Ubuntu-24.04-x86_64.zip
curl -fsSL --retry 3 --max-time 180 "$url" -o "$temp/sd.zip"
echo "d4ea6a1a1e3d98ae55efb136ea62c1e86406547896766fc14dd75cc75e9393dd  $temp/sd.zip" | sha256sum -c -
mkdir -p "$PREFIX/libexec/aurora-sd/bin"
unzip -q -j "$temp/sd.zip" -d "$PREFIX/libexec/aurora-sd/bin"
bin="$PREFIX/libexec/aurora-sd/bin"
chmod +x "$bin/sd-cli"
export LD_LIBRARY_PATH="$bin"
"$bin/sd-cli" --version
python3 -I -B - <<'PY'
from pathlib import Path
import sys
sys.path.insert(0, str(Path("compat").resolve()))
import aurora_sd_model
import aurora_taesd
aurora_sd_model.install()
aurora_taesd.install()
print("Verified the pinned Hassaku LCM model and TAESD decoder.")
PY
# Set up a fresh network namespace, then drop all elevated privileges before
# running either Python or sd-cli. Generated test data never leaves this job.
offline=(sudo unshare --net -- setpriv --reuid "$(id -u)" --regid "$(id -g)" --clear-groups
         env "HOME=$HOME" "PREFIX=$PREFIX" "LD_LIBRARY_PATH=$bin")
"${offline[@]}" python3 -I -B compat/aurora_draw.py setup
"${offline[@]}" bash bin/aurora draw status
"${offline[@]}" bash bin/aurora draw generate --preview "snow-capped mountain, forest, sunset, landscape, no people" | tee "$temp/preview.log"
grep -q '1 / 4' "$temp/preview.log"
grep -q '残り約' "$temp/preview.log"
grep -q '100%' "$temp/preview.log"
# Calibration renders stay private. Only the explicit --fast request below
# should add a third PNG. Runner wall times are not mobile benchmarks.
TIMEFORMAT='Offline CPU fast calibration took %3R s'
time "${offline[@]}" python3 -I -B compat/aurora_draw.py setup --fast
images=("$HOME"/Pictures/Aurora/*.png)
[[ ${#images[@]} == 2 ]]
TIMEFORMAT='Offline CPU fast 512 x 512 render took %3R s'
time "${offline[@]}" bash bin/aurora draw generate --fast "mountain lake, sunrise, no people" | tee "$temp/fast.log"
grep -q '100%' "$temp/fast.log"
grep -q '高速 512 × 512.*CPU.*[12]ステップ' "$temp/fast.log"
python3 -I -B - <<'PY'
from pathlib import Path
import stat
import zlib
images = list((Path.home() / 'Pictures/Aurora').glob('*.png'))
assert len(images) == 3
sizes = []
for path in images:
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    data = path.read_bytes()
    size = int.from_bytes(data[16:20], 'big')
    assert size in (256, 512) and data[16:20] == data[20:24]
    sizes.append(size)
    offset = 8
    compressed = bytearray()
    while offset < len(data):
        length = int.from_bytes(data[offset:offset+4], "big")
        chunk = data[offset+4:offset+8+length]
        assert zlib.crc32(chunk) == int.from_bytes(data[offset+8+length:offset+12+length], 'big')
        assert chunk[:4] not in (b'tEXt', b'zTXt', b'iTXt')
        if chunk[:4] == b'IDAT':
            compressed.extend(chunk[4:])
        offset += length + 12
    assert len(compressed) > 8192
    assert len(zlib.decompress(compressed)) in (size * (size * 3 + 1), size * (size * 4 + 1))
    print(f'Offline PNG passed: {size} x {size}, {len(data)} bytes')
assert sorted(sizes) == [256, 512, 512]
PY
