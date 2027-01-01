"""Pinned renderer messages, including progress bars split at CR or ESC[K."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "compat"))
from aurora_sd_log import RenderLog, parse_devices


START = "[I] sampling started: method=lcm, steps=4 --- sampling.cpp:59"
GPU = ("[V] unet compute buffer size: 123.45 MB(VRAM) on Vulkan0 "
       "(peak across 1 segment) --- execution_engine.cpp:1303")
VAE = GPU.replace("unet", "vae")
SAMPLE_DONE = "[I] sample completed in 29.02 s --- executor.cpp:22"
LOST = "ggml_vulkan: device lost on Vulkan0 waiting for submission (nodes 123 to 126):"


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
    def test_diagnostic_keeps_specific_cause_and_discards_private_payload(self):
        log = RenderLog("vulkan0")
        for line in (START, GPU, bar(1), "[E] unet compute failed: PRIVATE --- execution_engine.cpp:769"):
            log.feed(line)
        self.assertFalse(log.gpu_confirmed)
        self.assertEqual(log.step, 1)
        self.assertEqual(log.diagnostic(), "描画計算に失敗しました（COMPUTE・execution_engine.cpp:769）")
        log.feed("\033[31mggml_vulkan: device lost on PRIVATE waiting for submission (nodes 0 to 77):\033[0m")
        log.feed("[E] generate failed: unet graph execution failed on PRIVATE --- main.cpp:841")
        log.feed("[E] out of memory")
        self.assertEqual(log.diagnostic(), "GPU との接続が切れました（DEVICE_LOST）")
        self.assertNotIn("PRIVATE", repr(vars(log)))

    def test_known_renderer_errors(self):
        for text, expected in (
            ("[E] generate failed: unet graph execution failed on Vulkan0: vk::DeviceLostError", "DEVICE_LOST"),
            ("ggml_vulkan: error VK_ERROR_DEVICE_LOST at /PRIVATE:21", "DEVICE_LOST"),
            ("[E] unet compute failed: eErrorOutOfDeviceMemory", "MEMORY"),
            ("VK_ERROR_OUT_OF_HOST_MEMORY", "MEMORY"),
            ("[E] unet graph allocation failed", "MEMORY"),
            ("ggml_vulkan: Failed ggml_vk_create_buffer (PRIVATE)", "MEMORY"),
            ("ggml_vulkan: compute pipeline creation failed for PRIVATE", "SHADER"),
            ("Shaderc failed to compile PRIVATE", "SHADER"),
            ("[E] generate failed: non-finite tensor PRIVATE", "NAN"),
            ("[E] NaN detected in PRIVATE", "NAN"),
            ("[E] unet graph execution failed on PRIVATE", "GRAPH"),
            ("[E] Diffusion prediction failed", "COMPUTE"),
            ("ggml_vulkan: error VK_ERROR_UNKNOWN at /PRIVATE:42", "VULKAN"),
        ):
            with self.subTest(text=text):
                log = RenderLog("vulkan0")
                log.feed(text)
                self.assertEqual(log.error_code, expected)
                self.assertIn("（" + expected + "）", log.diagnostic())
                self.assertNotIn("PRIVATE", log.diagnostic())

    def test_diagnostic_ignores_prompt_and_unrecognized_locations(self):
        log = RenderLog("vulkan0")
        for line in ("[V] prompt: ggml_vulkan: device lost on PRIVATE", "ggml_vulkan: Found 1 Vulkan devices:",
                     "[E] generate failed: PRIVATE --- PRIVATE.cpp:42",
                     "[E] PRIVATE --- /PRIVATE/main.cpp:42", "[E] PRIVATE --- main.cpp:2 PRIVATE",
                     "[E] PRIVATE --- main.cpp:1234567", "[E] PRIVATE\nVK_ERROR_DEVICE_LOST",
                     "unknown error PRIVATE", "[E] PRIVATE"):
            log.feed(line)
            self.assertEqual(log.diagnostic(), "")
        log.feed("[E] PRIVATE --- dit.cpp:445")
        self.assertEqual(log.error_code, "")
        self.assertEqual(log.diagnostic(), "エンジンエラー（dit.cpp:445）")
        log.feed("[E] sampling failed")
        self.assertIn("COMPUTE", log.diagnostic())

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

    def test_gpu_vae_requires_decoding_on_selected_device(self):
        with self.assertRaises(ValueError):
            RenderLog("vulkan0", component="clip")
        for done in (bar(4), SAMPLE_DONE):
            log = RenderLog("vulkan0", component="vae")
            for line in (VAE, START, GPU, bar(1), VAE, done, GPU,
                         VAE.replace("Vulkan0", "Vulkan1"), VAE.replace("VRAM", "RAM"),
                         VAE.replace("[V] ", ""), VAE.replace("[V]", "[D]"),
                         VAE.replace("123.45", "0.00"), VAE.replace("vae", "clip"),
                         VAE.replace("execution_engine.cpp", "prompt.cpp"),
                         VAE + " trailing info", "[V] prompt: " + VAE):
                log.feed(line)
                self.assertFalse(log.gpu_confirmed, line)
            log.feed(VAE.replace("1 segment", "2 segments"))
            self.assertTrue(log.gpu_confirmed)
            log.feed("[W] Falling back to CPU")
            log.feed(VAE)
            self.assertFalse(log.gpu_confirmed)

        for component, event in (("unet", VAE), ("vae", "[W] fallback to CPU backend"),
                                 ("vae", "[I] vae_decode completed in 1.0 s --- executor.cpp:22")):
            log = RenderLog("vulkan0", component=component)
            for line in (START, SAMPLE_DONE, event, VAE):
                log.feed(line)
            self.assertFalse(log.gpu_confirmed)

    def test_fast_steps_and_proof_are_specific_to_the_selected_decoder(self):
        tae = VAE.replace("vae", "taesd")
        cpu = tae.replace("VRAM", "RAM").replace("Vulkan0", "CPU")
        for steps in (1, 2):
            for backend, good, wrong in (("vulkan0", tae, cpu), ("cpu", cpu, tae)):
                log = RenderLog(backend, "taesd", steps)
                for invalid in (START, bar(1), tae, cpu):
                    self.assertIsNone(log.feed(invalid))
                self.assertFalse(log.confirmed)
                self.assertEqual(log.feed(START.replace("steps=4", f"steps={steps}")), ("sampling", 10))
                log.feed(good)
                self.assertFalse(log.confirmed)
                if steps == 2:
                    self.assertEqual(log.feed(bar(1, 2)), ("sampling", 46))
                self.assertEqual(log.feed(bar(steps, steps)), ("decoding", 82))
                for invalid in (wrong, VAE, GPU, good + " fake", good.replace("123.45", "0.00")):
                    log.feed(invalid)
                    self.assertFalse(log.confirmed)
                log.feed(good)
                self.assertTrue(log.confirmed)
                self.assertEqual(log.gpu_confirmed, backend == "vulkan0")
                log.feed(LOST)
                self.assertFalse(log.confirmed)

    def test_device_loss_permanently_revokes_proof_even_without_error_prefix(self):
        for component, events in (("unet", (START, GPU)), ("vae", (START, SAMPLE_DONE, VAE))):
            for fault in (LOST, "VK_ERROR_DEVICE_LOST", "vk::DeviceLostError", "[W] " + LOST):
                log = RenderLog("vulkan0", component)
                for line in events:
                    log.feed(line)
                self.assertTrue(log.gpu_confirmed)
                for line in (fault, *events, "[E] sampling failed"):
                    log.feed(line)
                    self.assertTrue(log.failed)
                    self.assertEqual(log.error_code, "DEVICE_LOST")
                    self.assertFalse(log.gpu_confirmed)

        log = RenderLog("vulkan0")
        for line in (START, "[E] out of memory", LOST, GPU):
            log.feed(line)
        self.assertEqual(log.error_code, "DEVICE_LOST")
        self.assertEqual(log.step, 0)
        self.assertFalse(log.gpu_confirmed)

    def test_device_loss_reports_only_one_allowlisted_operation(self):
        log = RenderLog("vulkan0")
        log.feed("node 4: PRIVATE (ADD)")
        log.feed(LOST)
        for line in ("node 123: PRIVATE (SECRET)", "node 123: PRIVATE (MUL_MAT) [PRIVATE]",
                     "node 123456789: PRIVATE (MUL_MAT)", "[V] prompt: node 123: PRIVATE (ADD)"):
            log.feed(line)
        self.assertNotIn("#", log.diagnostic())
        log.feed("  node 123: PRIVATE (MUL_MAT) [1.25 GFLOP]")
        log.feed("  node 124: PRIVATE (ADD)")
        self.assertEqual(log.diagnostic(), "GPU との接続が切れました（DEVICE_LOST） 送信内 #123 MUL_MAT")
        self.assertNotIn("PRIVATE", repr(vars(log)))
