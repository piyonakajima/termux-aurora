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
suite=${1:-preview256}
python3 -I -B - "$suite" <<'PY'
from pathlib import Path
import sys
sys.path.insert(0, str(Path("compat").resolve()))
import aurora_sd_model
aurora_sd_model.install()
print("Verified the pinned model.")
if sys.argv[1] == "fast512":
    import aurora_taesd
    aurora_taesd.install()
    print("Verified the pinned TAESD decoder.")
PY

# Pin the ICD to Mesa's software implementation. The pinned ggml version normally
# excludes CPU adapters from its list, so expose the single ICD only to this test.
sudo unshare --net -- setpriv --reuid "$(id -u)" --regid "$(id -g)" --clear-groups \
    env -i "HOME=$HOME" PATH=/usr/bin:/bin "LD_LIBRARY_PATH=$temp/bin" \
    "VK_DRIVER_FILES=${icd[0]}" "VK_ICD_FILENAMES=${icd[0]}" "XDG_RUNTIME_DIR=$HOME" \
    GGML_VK_VISIBLE_DEVICES=0 LP_NUM_THREADS=4 python3 -I -B -u - "$suite" <<'PY'
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
from time import monotonic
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
def lavapipe(profile="default", threads=4):
    env = environment(profile, threads)
    for key in ("VK_DRIVER_FILES", "VK_ICD_FILENAMES", "XDG_RUNTIME_DIR",
                "LD_LIBRARY_PATH", "GGML_VK_VISIBLE_DEVICES", "LP_NUM_THREADS"):
        env[key] = os.environ[key]
    return env

# Record only the pinned renderer's component and buffer fields. Never print
# raw renderer output, which may include a prompt or a model path.
buffer_event = re.compile(
    r"(?:\[V\] )?(unet|vae|taesd|tae) compute buffer size: (\d{1,9}\.\d{2}) MB\((V?RAM)\) "
    r"on (CPU|Vulkan0) \(peak across ([1-9]\d*) segments?\) --- execution_engine\.cpp:\d+",
    re.ASCII | re.I)
diagnostic_fields = re.compile(
    r"\b(?:taesd|tae|unet|vae|compute buffer size|failed|loaded|loading|CPU|Vulkan0|V?RAM|"
    r"(?:execution_engine|sampling|executor)\.cpp:\d{1,6})\b", re.ASCII | re.I)

class Probe(draw.Progress):
    def feed(self, line):
        clean = re.sub(r"\x1b\[[0-9;?]*[mKhl]", "", line).strip()
        match = buffer_event.fullmatch(clean)
        if match:
            component, mb, memory, device, segments = match.groups()
            print(component, mb, "MB", memory, "on", device, "segments", segments)
            if device.lower() == "vulkan0" and float(mb) > 0:
                self.components.add(component.lower())
        elif self.info["fast"] and re.search(r"tae|compute buffer size", clean, re.I):
            fields = diagnostic_fields.findall(clean)[:8]
            if fields and len(self.diagnostics) < 12:
                self.diagnostics.add(" ".join(fields))
        super().feed(line)

def check(profile, size, fast=False):
    steps = 1 if fast else 4
    observed = set()
    def emit(event):
        observed.add(tracker.log.step)
        print(profile, event["percent"], "step", tracker.log.step)

    tracker = Probe(emit, "vulkan0", None, size=size, backend="gpu", run=1, runs=1,
                    profile=profile, steps=steps, fast=fast)
    tracker.components = set()
    tracker.diagnostics = set()
    with tempfile.TemporaryDirectory(dir=home) as folder:
        start = monotonic()
        image = draw.run_engine(Path(folder), draw.DEMO, 42, threading.Event(), tracker,
                                "vulkan0", size, profile=profile)
        elapsed = monotonic() - start
    if fast and not isinstance(image, bytes):
        print("Fast render failed at", tracker.log.stage, "after", f"{elapsed:.2f} s")
        for fields in sorted(tracker.diagnostics):
            print("Renderer fields:", fields)
    assert isinstance(image, bytes), (profile, tracker.log.diagnostic())
    assert tracker.log.total == steps and observed.issuperset(range(1, steps + 1)), "Missing sample steps"
    assert tracker.log.gpu_confirmed and tracker.log.stage == "saving", "Missing compute or output event"
    if profile == "decode":
        decoder = "taesd" if fast else "vae"
        assert tracker.components == {decoder}, f"Expected only {decoder} on Vulkan"
    else:
        assert "unet" in tracker.components, "Missing UNet on Vulkan"
    assert image[:8] == b"\x89PNG\r\n\x1a\n" and image[16:24] == size.to_bytes(4, "big") * 2
    assert len(image) > 4096 and image.endswith(bytes.fromhex("0000000049454e44ae426082"))
    print(profile, f"{size} x {size} offline, {steps} step(s), {elapsed:.2f} s on Lavapipe.")

suites = {"preview256": (256, ("default", "adreno", "mixed")),
          "segmented512": (512, ("segmented",)), "decode512": (512, ("decode",)),
          "fast512": (512, ("decode",))}
size, profiles = suites[sys.argv[1]]
with patch.object(draw, "engine", return_value=cli), patch.object(draw, "environment", lavapipe):
    for profile in profiles:
        check(profile, size, fast=sys.argv[1] == "fast512")
print("No hardware performance was measured.")
PY
