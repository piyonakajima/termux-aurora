"""Pinned renderer messages, including progress bars split at CR or ESC[K."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "compat"))
from aurora_sd_log import RenderLog, parse_devices


START = "[I] sampling started: method=lcm, steps=4 --- sampling.cpp:59"
GPU = ("[V] unet compute buffer size: 123.45 MB(VRAM) on Vulkan0 "
       "(peak across 1 segment) --- execution_engine.cpp:1303")
SAMPLE_DONE = "[I] sample completed in 29.02 s --- executor.cpp:22"


def bar(n, total=4, speed="12.00s/it", eta=""):
    width = int(50 * n / total)
    fill = "=" * width + (">" if n < total else "")
    return f"\r  |{fill:50s}| {n}/{total} - {speed:>10s}{eta}\x1b[K"


class DeviceListTests(unittest.TestCase):
    def test_strict_tsv_in_driver_order(self):
        text = ("[V] ggml_vulkan: found 2 devices\nCPU\tSnapdragon\n"
                "Vulkan0\tAdreno (TM) 840\r\nVulkan0\tAdreno (TM) 840\n"
                "Vulkan1\tARM Mali-G720\nCUDA0\tother\n")
        self.assertEqual(parse_devices(text),
                         [("vulkan0", "Adreno (TM) 840"), ("vulkan1", "ARM Mali-G720")])

    def test_no_software_or_untrusted_adapters(self):
        for desc in ("", " ", "llvmpipe (LLVM 18.1.8)", "SwiftShader Device (Subzero)",
                     "lavapipe", "LVP", "softpipe", "CPU (Vulkan)", "software renderer",
                     "mobile\tmore", "GPU\0", "GPU\x1b[32m", "Adreno\u202e840", "A" * 256,
                     "Adreno $(id)", "GPU: ;echo"):
            self.assertEqual(parse_devices("Vulkan0\t" + desc), [], desc)
        for name in ("Vulkan-1", "Vk0", "vulkan0,te=cpu", "Vulkan", "CPU", "Vulkan00", " Vulkan1"):
            self.assertEqual(parse_devices(name + "\tAdreno"), [])
        self.assertEqual(parse_devices("Vulkan0\tAdreno\nvulkan0\tllvmpipe"), [])


class RenderLogTests(unittest.TestCase):
    def test_progress_is_monotonic_and_never_declares_a_saved_file(self):
        log = RenderLog("cpu")
        self.assertEqual(log.feed("[I] Detected model family: SD1 (file.gguf) --- generation.cpp:141"),
                         ("loading", 2))
        self.assertEqual(log.feed("[I] Conditioner model weights: 132.75 MiB --- model_runtime.cpp:513"),
                         ("encoding", 6))
        self.assertEqual(log.feed(START), ("sampling", 10))
        self.assertIsNone(log.feed("  |####  | 1/4 - 34.33MB/s"))
        self.assertIsNone(log.feed(bar(0, speed="first step 2s")))
        self.assertIsNone(log.feed(bar(3, total=5)))
        self.assertEqual(log.feed(bar(1, eta=" - ETA 00:36")), ("sampling", 28))
        self.assertEqual(log.feed(bar(2, speed="2.00it/s")), ("sampling", 46))
        self.assertIsNone(log.feed(bar(1)))
        self.assertIsNone(log.feed(START))
        self.assertEqual(log.feed(bar(3)), ("sampling", 64))
        self.assertEqual(log.feed(bar(4)), ("decoding", 82))
        self.assertEqual((log.step, log.total), (4, 4))
        self.assertIsNone(log.feed(SAMPLE_DONE))
        self.assertEqual(log.feed(bar(1, total=4)), ("decoding", 86))
        self.assertEqual(log.feed(bar(4, total=4)), ("decoding", 98))
        self.assertEqual(log.feed("[I] vae_decode completed in 218.04 ms --- executor.cpp:22"), ("saving", 99))
        self.assertFalse(log.gpu_confirmed)

    def test_requires_executed_denoiser_on_selected_device(self):
        log = RenderLog("vulkan0")
        log.feed(GPU)
        self.assertFalse(log.gpu_confirmed)
        log.feed(START)
        for line in ("[V] Initializing backend: Vulkan0 --- ggml_extend_backend.cpp:562",
                     "Vulkan0\tAdreno (TM) 840", GPU.replace("unet", "vae"),
                     GPU.replace("unet", "clip"), GPU.replace("[V]", "[D]"),
                     GPU.replace("Vulkan0", "Vulkan1"), GPU.replace("VRAM", "RAM"),
                     GPU.replace("123.45", "0.00"), GPU.replace("Vulkan0", "CPU"),
                     GPU.replace("execution_engine.cpp", "prompt.cpp"),
                     "[V] prompt: " + GPU, "x\n" + GPU, GPU + " untrusted", "x" * 10000):
            self.assertIsNone(log.feed(line))
            self.assertFalse(log.gpu_confirmed, line)
        log.feed(GPU.replace("[V]", "\x1b[37;1m[V]\x1b[0m").replace("1 segment", "4 segments"))
        self.assertTrue(log.gpu_confirmed)
        log.feed(GPU.replace("VRAM", "RAM").replace("Vulkan0", "CPU"))
        self.assertTrue(log.gpu_confirmed)  # GGML may also allocate auxiliary host buffers.
        self.assertEqual(log.feed(SAMPLE_DONE), ("decoding", 82))
        self.assertEqual(log.step, 4)
        self.assertTrue(log.gpu_confirmed)
        self.assertIsNone(log.feed("[E] generation failed"))
        self.assertFalse(log.gpu_confirmed)

    def test_rejects_late_or_fallback_compute(self):
        for event in (SAMPLE_DONE, "[W] Falling back to CPU", "[W] fallback to CPU backend",
                      "[E] Vulkan allocation failed", bar(4)):
            log = RenderLog("vulkan0")
            log.feed(START)
            log.feed(event)
            log.feed(GPU)
            self.assertFalse(log.gpu_confirmed)
        log = RenderLog("cpu")
        log.feed(START)
        log.feed(GPU)
        self.assertFalse(log.gpu_confirmed)
