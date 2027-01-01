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
# plan. Dry runs lower log levels to debug. A VAE event is proof only for a
# run explicitly requesting GPU decoding, never for GPU denoising.
_COMPUTE_STAGE = {"unet": "sampling", "vae": "decoding", "taesd": "decoding"}
_COMPUTE = re.compile(r"\[V\] (unet|vae|taesd) compute buffer size: (\d{1,9}\.\d{2}) MB"
                      r"(?:\(VRAM\) on (Vulkan\d{1,3})|\(RAM\) on (CPU)) \(peak across [1-9]\d* segments?\) "
                      r"--- execution_engine\.cpp:[1-9]\d*", re.ASCII)
_START = re.compile(r"(?:\[I\] )?sampling started: method=lcm, steps=(1|2|4) --- sampling\.cpp:\d+", re.I)
_END = re.compile(r"(?:\[I\] )?(sample|vae_decode|DGL execution) completed in [0-9.]+ m?s "
                  r"--- executor\.cpp:\d+")
_FALLBACK = re.compile(r"(?:fall(?:ing)? ?back|switch(?:ed|ing)?) to (?:the )?cpu\b", re.I)

# sd-cli can wrap a driver error in several more generic messages. Keep the
# first specific cause, never the original text (it may include the prompt).
_ERROR = re.compile(r"^(?:\[E\] |(?:\[[WIV]\] )?ggml_vulkan: |generate failed: |Shaderc failed |"
                    r"(?:what\(\): +)?(?:vk::|VK_ERROR_|eError))", re.ASCII | re.I)
# The driver may list nodes in the lost submission. Tensor names may contain
# private data. Keep only a bounded index and a known operation, never the name.
_NODE = re.compile(r"node ([0-9]{1,6}): [^\x00-\x1f]{0,128} \(([A-Z0-9_]{2,32})\)"
                   r"(?: \[[0-9]{1,7}\.[0-9]{2} GFLOP\])?")
_OPS = {"MUL_MAT", "MUL_MAT_ID", "CONV_2D", "CONV_3D", "FLASH_ATTN_EXT", "IM2COL",
        "SOFT_MAX", "GROUP_NORM", "NORM", "RMS_NORM", "UPSCALE", "ROPE", "UNARY",
        "ADD", "MUL", "SCALE", "CPY", "CONT", "GET_ROWS"}
_SOURCE = re.compile(r" --- ((?:execution_engine|ggml_extend_backend|ggml-vulkan|sampling|"
                     r"generation|model_runtime|executor|dit|predictor|main)\.cpp:[1-9][0-9]{0,5})$")
_CAUSES = (
    (4, "DEVICE_LOST", "GPU との接続が切れました", r"device[ _]?lost|device fault on"),
    (3, "MEMORY", "メモリを確保できません", r"out[ _]?of[ _]?(?:(?:host|device|pool)[ _]?)?memory|"
     r"failed to (?:allocate|reserve memory)|allocation failed|memory allocation of size|"
     r"failed ggml_vk_create_buffer|bad_alloc"),
    (3, "SHADER", "GPU のシェーダー準備に失敗しました", r"shaderc failed|(?:shader module|"
     r"compute pipeline|pipeline layout) creation failed|vkCreateComputePipelines"),
    (3, "NAN", "計算結果に異常値があります", r"\bnan\b|non-finite"),
    (2, "GRAPH", "計算グラフの実行に失敗しました", r"graph execution failed"),
    (1, "COMPUTE", "描画計算に失敗しました", r"compute failed|diffusion prediction failed|sampling failed"),
    (1, "VULKAN", "Vulkan でエラーが発生しました", r"VK_ERROR_|vk::\w+Error|eError\w+|ggml_vulkan: error"),
)


class RenderLog:
    """One run. Percent is stage-weighted, not an elapsed-time clock."""

    def __init__(self, backend, component="unet", steps=4):
        if component not in _COMPUTE_STAGE or steps not in (1, 2, 4):
            raise ValueError("unsupported render settings")
        self.component = component
        self.backend = backend.lower()
        self.confirmed = False
        self.started = False
        self.failed = False
        self.error_code = ""
        self.step = 0
        self.total = steps
        self.tiles_done = self.tiles_total = 0
        self.stage = "loading"
        self.percent = 0
        self._priority = -1
        self._diagnosis = ""
        self._node = ""

    @property
    def gpu_confirmed(self):
        return self.backend != "cpu" and self.confirmed

    def _diagnose(self, line):
        source = _SOURCE.search(line)
        for priority, code, message, pattern in _CAUSES:
            if priority <= self._priority:
                return
            if re.search(pattern, line, re.ASCII | re.I):
                location = "・" + source[1] if source else ""
                self._diagnosis = f"{message}（{code}{location}）"
                self.error_code = code
                self._priority = priority
                return
        if source and self._priority < 0:
            self._diagnosis = f"エンジンエラー（{source[1]}）"
            self._priority = 0

    def diagnostic(self):
        return self._diagnosis + self._node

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
        if _ERROR.match(line):
            self._diagnose(line)
        if self.error_code == "DEVICE_LOST":
            self.failed = True
            self.confirmed = False
            node = _NODE.fullmatch(line)
            if not self._node and node and node[2] in _OPS:
                self._node = f" 送信内 #{int(node[1])} {node[2]}"
            return None
        if line.startswith("[E] ") or _FALLBACK.search(line):
            self.failed = True
            self.confirmed = False
            return None
        if line.startswith("[I] Detected model family: "):
            return self._update("loading", 2)
        if line.startswith("[I] Conditioner model weights: "):
            return self._update("encoding", 6)
        start = _START.fullmatch(line)
        if start and int(start[1]) == self.total:
            self.started = True
            return self._update("sampling", 10)
        if self.started and self.stage == _COMPUTE_STAGE[self.component] and not self.failed:
            match = _COMPUTE.fullmatch(line)
            if (match and match[1] == self.component and (match[3] or match[4]).lower() == self.backend
                    and float(match[2]) > 0):
                self.confirmed = True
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
                return self._update("sampling" if done < count else "decoding", 10 + 72 * done // count)
            if self.stage == "decoding":
                self.tiles_done, self.tiles_total = done, count
                return self._update("decoding", 82 + 16 * done // count)
        return None
