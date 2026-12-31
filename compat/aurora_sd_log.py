"""Interpret stable-diffusion.cpp 400a530 output without forwarding its text."""
import re


# sd_list_devices emits TSV. Never use a description as a device selector.
_VULKAN = re.compile(r"vulkan(?:0|[1-9][0-9]{0,2})", re.ASCII | re.I)
_SOFTWARE = re.compile(r"swiftshader|lavapipe|llvmpipe|softpipe|software|\bcpu\b|\blvp\b", re.I)
_ANSI = re.compile(r"\x1b\[[0-9;?]*[mKhl]")


def parse_devices(text):
    devices = {}
    for line in text.split("\n"):
        name, tab, desc = line.rstrip("\r").partition("\t")
        if not tab or not _VULKAN.fullmatch(name):
            continue
        name = name.lower()
        desc = desc.strip(" ")
        if (not 1 <= len(desc) <= 255 or not desc.isprintable() or _SOFTWARE.search(desc)
                or not re.fullmatch(r"[a-zA-Z0-9 ()_.,:+/\[\]®™-]+", desc)
                or not re.search(r"[a-zA-Z]", desc)):
            desc = None
        # Ambiguous names must not select a different adapter.
        if name in devices and devices[name] != desc:
            desc = None
        devices[name] = desc
    return [(key, value[:80]) for key, value in devices.items() if value]


# core/console_output.cpp writes CR-delimited bars for tensors (#), steps (=)
# and tiles (=). Only the last two use iterations per second or seconds per step.
_BAR = re.compile(r"\|[=> ]{1,50}\| +(\d{1,5})/(\d{1,5}) - +[0-9.]+(?:s/it|it/s)"
                  r"(?: - ETA [0-9:]+)?", re.ASCII)
# This is emitted *after* compute, unlike the list of devices or the placement
# plan. Dry runs lower log levels to debug. Only accept the SD1 denoiser (UNet),
# not text encoding, parameter storage, or a VAE running alone on the GPU.
_COMPUTE = re.compile(r"(?:\[V\] )?unet compute buffer size: (\d{1,9}\.\d{2}) MB\(VRAM\) "
                      r"on (Vulkan\d{1,3}) \(peak across [1-9]\d* segments?\) "
                      r"--- execution_engine\.cpp:\d+", re.ASCII | re.I)
_START = re.compile(r"(?:\[I\] )?sampling started: method=lcm, steps=4 --- sampling\.cpp:\d+", re.I)
_END = re.compile(r"(?:\[I\] )?(sample|vae_decode|DGL execution) completed in [0-9.]+ m?s "
                  r"--- executor\.cpp:\d+")
_FALLBACK = re.compile(r"(?:fall(?:ing)? ?back|switch(?:ed|ing)?) to (?:the )?cpu\b", re.I)


class RenderLog:
    """One four-step run. Percent is stage-weighted, not an elapsed-time clock."""

    def __init__(self, backend):
        self.backend = backend.lower()
        self.gpu_confirmed = False
        self.failed = False
        self.step = 0
        self.total = 4
        self.tiles_done = self.tiles_total = 0
        self.stage = "loading"
        self.percent = 0

    def _update(self, stage, percent):
        if percent > self.percent:
            self.stage, self.percent = stage, percent
            return stage, percent

    def feed(self, line):
        if len(line) > 4096:
            return None
        line = _ANSI.sub("", line).strip()
        if "\n" in line or "\r" in line or "\x00" in line:
            return None
        if line.startswith("[E] ") or _FALLBACK.search(line):
            self.failed = True
            self.gpu_confirmed = False
            return None
        if line.startswith("[I] Detected model family: "):
            return self._update("loading", 2)
        if line.startswith("[I] Conditioner model weights: "):
            return self._update("encoding", 6)
        if _START.fullmatch(line):
            return self._update("sampling", 10)
        if self.stage == "sampling" and not self.failed:
            match = _COMPUTE.fullmatch(line)
            if match and match[2].lower() == self.backend and float(match[1]) > 0:
                self.gpu_confirmed = True
        match = _END.fullmatch(line)
        if match:
            if match[1] == "sample":
                self.step = self.total
                return self._update("decoding", 82)
            return self._update("saving", 99)
        match = _BAR.fullmatch(line)
        if match:
            done, count = int(match[1]), int(match[2])
            if not 0 < done <= count:
                return None
            if self.stage == "sampling" and count == self.total and done > self.step:
                self.step = done
                return self._update("sampling" if done < count else "decoding", 10 + 18 * done)
            if self.stage == "decoding":
                self.tiles_done, self.tiles_total = done, count
                return self._update("decoding", 82 + 16 * done // count)
        return None
