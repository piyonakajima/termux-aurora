"""Check fixed GPU jobs and the subprocess lifetime without an Android device."""
from concurrent.futures import ThreadPoolExecutor
import fcntl
import os
from pathlib import Path
import sys
import tempfile
from time import monotonic, sleep
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "compat"))
import aurora_batch as batch
import aurora_gpu as gpu


class FixedWork(unittest.TestCase):
    def test_range(self):
        for start, count in ((0, 1), (1_000_000, 64), (32, 32)):
            batch._check(start, count)
        for start, count in ((True, 2), (24, False), (-1, 3), (2, 0), (2, 65),
                             (1_000_001, 1), (0.0, 1), (1, "3")):
            with self.assertRaises(batch.BatchError):
                batch.Engine().batch(start, count)

    @unittest.skipUnless(sys.platform == "linux" and not os.path.isdir("/system"),
                         "Use a desktop Mesa context only")
    def test_mesa_reference_and_nonsequential_batches(self):
        # Use the private kernel only. The production worker rejects software.
        with patch.dict(os.environ, EGL_PLATFORM="surfaceless", LIBGL_ALWAYS_SOFTWARE="1"):
            try:
                with gpu._context() as bind:
                    name = gpu._info(bind)["gpu"].lower()
            except gpu.GPUError as exc:
                self.skipTest(str(exc))
            if "llvmpipe" not in name and "softpipe" not in name:
                self.skipTest("No Mesa software renderer")
            with gpu._context() as bind:
                gemm = gpu._Gemm(bind, 512)
                kernel = batch._Kernel(gemm)
                first = kernel.batch(0, 1)
                self.assertEqual(first, "d53fdacc060713022a2ce05c7ce2e2d1fb2b9eb16eec63c6a67b60b3c26efb57")
                # A batch crossing a rotation boundary has the same final
                # matrix as the last operation alone, but a separate job ID.
                checksum = kernel.batch(126, 4)
                full = gemm.read()
                self.assertNotEqual(kernel.batch(129, 1), checksum)
                self.assertEqual(gemm.read(), full)
                self.assertEqual(kernel.batch(0, 1), first)
                with patch.object(gemm, "read", return_value=full):
                    with self.assertRaises(batch.BatchError):
                        kernel.batch(0, 1)
                gemm.reference = full
                with self.assertRaises(batch.BatchError):
                    batch._Kernel(gemm)


_STUB = """
import json, os, sys, time
from pathlib import Path
assert not any(k in os.environ for k in ("DISPLAY", "EGL_PLATFORM", "LD_LIBRARY_PATH"))
print(json.dumps({"info": {"gpu": "test", "gl": "ES 3.2", "vendor": "test"}}), flush=True)
for line in sys.stdin:
    start, count = json.loads(line)
    if start == 10:
        Path.home().joinpath("waiting").touch()
        time.sleep(30)
    if start == 20:
        os._exit(2)
    print(json.dumps({"digest": "a" * (64 if start != 30 else 1)}), flush=True)
"""


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, HOME=str(self.home), DISPLAY=":99",
                                     EGL_PLATFORM="test", LD_LIBRARY_PATH="test"))

    def stub(self):
        child = self.home / "fake worker.py"
        child.write_text(_STUB)
        self.enterContext(patch.object(batch, "__file__", str(child)))
        return batch.Engine()

    def test_gpu_exclusion(self):
        state = self.home / ".local/state/aurora"
        state.mkdir(parents=True)
        with (state / "gpu.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            with self.assertRaisesRegex(batch.BatchError, "測定中"):
                with batch.Engine():
                    self.fail("GPU has two owners")

    def test_reuse_and_shutdown(self):
        with self.stub() as engine:
            self.assertEqual(engine.info["gl"], "ES 3.2")
            child = engine._child
            for start in (0, 32, 64):
                self.assertEqual(engine.batch(start, 32), "a" * 64)
                self.assertIs(engine._child, child)
        self.assertEqual(child.poll(), 0)
        engine.close()
        with self.assertRaises(batch.BatchError):
            engine.batch(0, 32)

    def test_fail_closed(self):
        for start in (10, 20, 30):
            with self.stub() as engine, patch.object(batch, "_TIMEOUT", .2):
                child = engine._child
                with self.assertRaises(batch.BatchError):
                    engine.batch(start, 32)
                self.assertIsNotNone(child.poll())

    def test_cancel_from_another_thread(self):
        with ThreadPoolExecutor(max_workers=1) as pool, self.stub() as engine:
            child = engine._child
            future = pool.submit(engine.batch, 10, 32)
            deadline = monotonic() + 3
            while not (self.home / "waiting").exists():
                self.assertLess(monotonic(), deadline)
                sleep(.01)
            engine.close()
            with self.assertRaisesRegex(batch.BatchError, "中止"):
                future.result(timeout=2)
            self.assertIsNotNone(child.poll())
