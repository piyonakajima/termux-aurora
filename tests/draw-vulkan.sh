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
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path("compat").resolve()))
from aurora_sd_log import parse_devices, RenderLog
from aurora_sd_model import MODEL

home = Path.home()
cli = home.parent / "bin/sd-cli"
listing = subprocess.run([cli, "--list-devices"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         text=True, timeout=90, check=True).stdout
assert re.search(r"^vulkan0\t.*(?:llvmpipe|lavapipe)", listing, re.I | re.M), "Lavapipe missing"
assert not parse_devices(listing), "Software Vulkan must never count as hardware"
print("Verified software adapter exclusion. Starting isolated Vulkan API check.")
(home / "prompt.txt").write_text("mountain lake at sunrise, pine trees, landscape, no people")
args = [cli, "-m", MODEL, "--prompt-file", "prompt.txt", "-o", "image.png",
        "--backend", "vulkan0", "--auto-fit", "off", "--rng", "cpu", "--threads", "4",
        "-W", "256", "-H", "256", "--steps", "4", "--cfg-scale", "1", "--sampling-method", "lcm",
        "--clip-skip", "2", "--seed", "42", "--vae-tiling", "--disable-image-metadata", "--log-level", "verbose"]
log = RenderLog("vulkan0")
steps = set()
with subprocess.Popen(args, cwd=home, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                      text=True, errors="replace") as proc:
    for line in proc.stdout:
        # Only fixed renderer diagnostics are eligible for CI output. No user
        # prompt, image or raw log is published as a workflow artifact.
        if re.match(r"^\[[VI]\] (unet compute buffer size: |sampling started: )", line):
            print(line.strip()[:180])
        if event := log.feed(line):
            steps.add(log.step)
            print("Progress", *event, "step", log.step)
    assert proc.wait() == 0, "Vulkan render failed"
assert steps.issuperset({1, 2, 3, 4}), "Missing sample steps"
assert log.gpu_confirmed and log.stage == "saving", "Missing compute or output event"
image = (home / "image.png").read_bytes()
assert image[:8] == b"\x89PNG\r\n\x1a\n" and image[16:24] == bytes.fromhex("0000010000000100")
assert len(image) > 4096 and image.endswith(bytes.fromhex("0000000049454e44ae426082"))
print("Validated 256 x 256 offline render and all four steps. No hardware performance was measured.")
PY
