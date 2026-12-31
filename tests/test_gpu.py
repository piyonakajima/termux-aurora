"""Host GPU checks. Mesa may run the shader test but cannot report a score."""
import ctypes
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "compat"))
import aurora_gpu as gpu


class DeviceTests(unittest.TestCase):
    def test_android_opens_only_system_libraries(self):
        libdir = "/system/lib64/" if ctypes.sizeof(ctypes.c_void_p) == 8 else "/system/lib/"
        with patch("aurora_gpu.os.path.isdir", return_value=True), \
                patch("aurora_gpu.C.CDLL", side_effect=OSError()) as load:
            with self.assertRaises(gpu.GPUError):
                gpu._load("libGLESv3.so", "libGLESv2.so", "libGLESv2.so.2")
        self.assertEqual([call.args[0] for call in load.call_args_list],
                         [libdir + "libGLESv3.so", libdir + "libGLESv2.so"])

    def test_gl_version(self):
        values = {0x1F00: b"vendor", 0x1F01: b"renderer", 0x1F02: b"OpenGL ES 3.1 build 1"}
        def bind(name, *_):
            return values.get if name == "GetString" else lambda: 0
        self.assertEqual(gpu._info(bind), dict(vendor="vendor", gpu="renderer", gl="OpenGL ES 3.1 build 1"))
        for invalid in (b"OpenGL ES 3.0", b"OpenGL ES 2.0", b"4.5", None):
            values[0x1F02] = invalid
            with self.assertRaises(gpu.GPUError):
                gpu._info(bind)

    def test_renderer_filter(self):
        for name in ("llvmpipe (LLVM 19)", "softpipe", "Mesa lavapipe",
                     "ANGLE (Google, Vulkan SwiftShader Device (Subzero))",
                     "ANGLE (Microsoft Basic Render Driver)", "ANGLE (Vulkan CPU device)"):
            with self.subTest(name=name), self.assertRaisesRegex(gpu.GPUError, "ソフトウェア"):
                gpu._hardware(dict(gpu=name))
        for name in ("Adreno (TM) 840", "ANGLE (Qualcomm, Adreno)", "Mali-G715"):
            self.assertEqual(gpu._hardware(dict(gpu=name))["gpu"], name)

    def test_invalid_duration_rejected_before_loading_any_driver(self):
        with patch("aurora_gpu._context") as context:
            for value in (0, -1, 31, float("nan"), float("inf"), True, None, "30"):
                with self.assertRaises(gpu.GPUError):
                    gpu.benchmark(value)
            context.assert_not_called()


class MatrixTests(unittest.TestCase):
    def test_cpu_reference_and_corruption(self):
        n = 32
        a, b = gpu._inputs(n)
        result = [sum(x*y for x, y in zip(a[i::n], b[j::n]))
                  for i in range(n) for j in range(n)]
        gpu._verify(a, b, result, n)
        result[-1] += 1
        with self.assertRaises(gpu.GPUError):
            gpu._verify(a, b, result, n)

    def test_synchronization_and_gl_errors(self):
        kernel = object.__new__(gpu._Gemm)
        kernel.n, kernel.offset, kernel.location = 512, -1, 2
        calls = Mock()
        kernel.shift, kernel.dispatch = calls.shift, calls.dispatch
        kernel.barrier, kernel.finish = calls.barrier, calls.finish
        kernel.error = calls.error
        calls.error.return_value = 0x0505
        with self.assertRaisesRegex(gpu.GPUError, "0x0505"):
            kernel.run(2)
        self.assertEqual([call[0] for call in calls.method_calls],
                         ["shift", "dispatch", "barrier"] * 2 + ["finish", "error"])
        calls.dispatch.assert_called_with(16, 16, 1)

    def test_elapsed_includes_validation_but_not_callback(self):
        kernel = Mock(n=512)
        elapsed = 0
        events = []
        counts = []
        def run(repeats):
            nonlocal elapsed
            self.assertIn(repeats, range(1, 65))
            elapsed += repeats / 1024
            counts.append(repeats)
        def validate():
            nonlocal elapsed
            elapsed += 1 / 64
        def report(event):
            nonlocal elapsed
            events.append(event)
            elapsed += 3
        kernel.run, kernel.validate = run, validate
        info = dict(gpu="test", vendor="test", gl="test")
        with patch("aurora_gpu.perf_counter", side_effect=lambda: elapsed):
            result = gpu._measure(kernel, 5, report, info)
        self.assertEqual(len(events), 5)
        self.assertEqual(result["samples"], 5)
        self.assertEqual(result["seconds"], events[-1]["elapsed"])
        self.assertGreaterEqual(result["seconds"], 5)
        self.assertLess(result["seconds"], 5.2)
        self.assertAlmostEqual(result["gflops"], 2 * 512**3 * sum(counts) / result["seconds"] / 1e9)
        self.assertEqual(result["first"], events[0]["gflops"])
        self.assertEqual(result["last"], events[-1]["gflops"])
        self.assertEqual(result["peak"], max(e["gflops"] for e in events))

    @unittest.skipUnless(sys.platform == "linux" and not os.path.isdir("/system"),
                         "Only run on a Linux host with Mesa")
    def test_mesa_correctness_only(self):
        # The Debian runner may have EGL for X11 but no software DRI device.
        with patch.dict(os.environ, EGL_PLATFORM="surfaceless", LIBGL_ALWAYS_SOFTWARE="1"):
            try:
                with gpu._context() as bind:
                    info = gpu._info(bind)
            except gpu.GPUError as exc:
                self.skipTest(str(exc))
            if not any(text in info["gpu"].lower() for text in ("llvmpipe", "softpipe")):
                self.skipTest("Mesa software renderers are not installed")
            with self.assertRaisesRegex(gpu.GPUError, "ソフトウェア"):
                gpu.probe()
            progress = Mock()
            with self.assertRaisesRegex(gpu.GPUError, "ソフトウェア"):
                gpu.benchmark(1, progress)
            progress.assert_not_called()
            with gpu._context() as bind:
                # Exercise the actual ES shader and readback, never the timer.
                kernel = gpu._Gemm(bind, gpu._SIZE)
                kernel.run(1)
                kernel.validate()
                kernel.run(2)
                kernel.validate()
                kernel.offset -= 1
                with self.assertRaises(gpu.GPUError):
                    kernel.validate()
