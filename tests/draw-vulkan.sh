#!/usr/bin/env bash
# Probe the actual CLI format using a software driver on an isolated Ubuntu runner.
# Neither the device selection override nor this software device is used by Aurora.
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && $(uname -sm) == 'Linux x86_64' ]] || exit 2
cd "$(dirname -- "${BASH_SOURCE[0]}")/.."
temp=$(mktemp -d)
trap 'rm -rf -- "$temp"' EXIT
export HOME=$temp/home
mkdir -m 700 "$HOME" "$temp/bin"
url=https://github.com/leejet/stable-diffusion.cpp/releases/download/master-1352-400a530/sd-master-400a530-bin-Linux-Ubuntu-24.04-x86_64-vulkan.zip
curl -fsSL --retry 3 --max-time 180 "$url" -o "$temp/sd.zip"
echo "62a5d3f3913ec80cda499c2d2bd52e6d2e49eff6aa021dfbb2a5aa2bb8193d61  $temp/sd.zip" | sha256sum -c -
unzip -q -j "$temp/sd.zip" -d "$temp/bin"
chmod +x "$temp/bin/sd-cli"
icd=(/usr/share/vulkan/icd.d/lvp_icd*.json)
[[ -f ${icd[0]} ]]
python3 -I -B - <<'PY'
from pathlib import Path
import sys
sys.path.insert(0, str(Path("compat").resolve()))
import aurora_sd_model
aurora_sd_model.install()
print("Verified the pinned model.")
PY

# Pin the ICD to Mesa's software implementation. The pinned ggml version normally
# excludes CPU adapters from its list, so expose the single ICD only to this test.
sudo unshare --net -- setpriv --reuid "$(id -u)" --regid "$(id -g)" --clear-groups \
    env -i "HOME=$HOME" PATH=/usr/bin:/bin "LD_LIBRARY_PATH=$temp/bin" \
    "VK_DRIVER_FILES=${icd[0]}" "VK_ICD_FILENAMES=${icd[0]}" "XDG_RUNTIME_DIR=$HOME" \
    GGML_VK_VISIBLE_DEVICES=0 LP_NUM_THREADS=4 python3 -I -B -u - <<'PY'
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
from unittest.mock import patch

sys.path.insert(0, str(Path("compat").resolve()))
import aurora_draw as draw

home = Path.home()
cli = home.parent / "bin/sd-cli"
listing = subprocess.run([cli, "--list-devices"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         text=True, timeout=90, check=True).stdout
assert re.search(r"^vulkan0\t.*(?:llvmpipe|lavapipe)", listing, re.I | re.M), "Lavapipe missing"
assert not draw.parse_devices(listing), "Software Vulkan must never count as hardware"
print("Verified software adapter exclusion. Starting isolated Vulkan API check.")

# Use production arguments, GPU settings, pipe reader and progress parser.
# Only the executable location and isolated test driver differ from the phone.
environment = draw.environment
def lavapipe(profile="default"):
    env = environment(profile)
    for key in ("VK_DRIVER_FILES", "VK_ICD_FILENAMES", "XDG_RUNTIME_DIR",
                "LD_LIBRARY_PATH", "GGML_VK_VISIBLE_DEVICES", "LP_NUM_THREADS"):
        env[key] = os.environ[key]
    return env

def check(profile):
    steps = set()
    def emit(event):
        steps.add(tracker.log.step)
        print(profile, event["percent"], "step", tracker.log.step)

    tracker = draw.Progress(emit, "vulkan0", None, size=256, backend="gpu", run=1, runs=1)
    with tempfile.TemporaryDirectory(dir=home) as folder:
        image = draw.run_engine(Path(folder), draw.DEMO, 42, threading.Event(), tracker,
                                "vulkan0", 256, profile=profile)
    assert isinstance(image, bytes), (profile, tracker.log.diagnostic())
    assert steps.issuperset({1, 2, 3, 4}), "Missing sample steps"
    assert tracker.log.gpu_confirmed and tracker.log.stage == "saving", "Missing compute or output event"
    assert image[:8] == b"\x89PNG\r\n\x1a\n" and image[16:24] == bytes.fromhex("0000010000000100")
    assert len(image) > 4096 and image.endswith(bytes.fromhex("0000000049454e44ae426082"))
    print(profile, "validated 256 x 256 offline render and all four steps.")

with patch.object(draw, "engine", return_value=cli), patch.object(draw, "environment", lavapipe):
    for profile in ("default", "adreno", "mixed"):
        check(profile)
print("No hardware performance was measured.")
PY
