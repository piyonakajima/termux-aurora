"""On-device calibration decisions. Timings here are synthetic."""
from contextlib import redirect_stderr, redirect_stdout
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "compat"))
import aurora_draw as draw


class CalibrationTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, HOME=str(self.home), PREFIX=str(self.home)))
        self.enterContext(patch.object(draw, "FAST_THREADS", 6))
        self.enterContext(patch.object(draw.model, "ready", return_value=True))
        self.enterContext(patch.object(draw.tae, "ready", return_value=True))
        self.install = self.enterContext(patch.object(draw.tae, "install"))
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        self.enterContext(redirect_stderr(io.StringIO()))
        self.runs = []
        for backend in ("cpu", "gpu"):
            engine = draw.engine(backend)
            engine.parent.mkdir(parents=True)
            engine.touch(mode=0o700)
        draw.private_dir(draw.state_dir())
        self.file = draw.state_dir() / "fast-512-v1.txt"

    def tune(self, *seconds):
        times = iter(seconds)
        def render(prompt, emit, cancel, *, seed, action, trial):
            self.assertEqual((prompt, seed), (draw.EXAMPLE, draw.BENCH_SEED))
            self.runs.append((action, *trial))
            elapsed = next(times)
            if elapsed is None:
                return draw.fail("unavailable")
            return dict(status="done", backend={"fast": "cpu", "fgpu": "gpu"}[action],
                        elapsed=elapsed, steps=trial[0], threads=trial[1], target_met=elapsed <= 30)
        with patch.object(draw.DrawSession, "reply", side_effect=render):
            result = draw.main(["setup", "--fast"])
        self.assertIsNone(next(times, None))
        self.install.assert_called_once()
        return result

    def test_measured_gpu_two_steps_and_no_stale_gpu(self):
        self.assertEqual(self.tune(21, 12, 24.123), 0)
        self.assertEqual(self.runs, [("fast", 1, 6), ("fgpu", 1, 6), ("fgpu", 2, 6)])
        self.assertEqual(draw.fast_settings(True), dict(fast_steps=2, fast_gpu=True, fast_threads=6,
                                                        fast_seconds=24.123))
        draw.engine("gpu").unlink()
        self.assertFalse(draw.status()["fast_gpu"])
        self.assertEqual(draw.status()["fast_steps"], 1)

    def test_slow_two_steps_does_not_displace_fast_one(self):
        self.assertEqual(self.tune(14, None, 30.01), 0)
        self.assertEqual(draw.status()["fast_steps"], 1)
        self.assertEqual(draw.status()["fast_seconds"], 14)

    def test_small_thread_pool_if_device_misses_and_honest_result(self):
        self.assertEqual(self.tune(44, 31, 30.001), 0)
        self.assertIn("30秒超過", self.out.getvalue().split("採用した設定")[1])
        self.assertEqual(draw.status()["fast_threads"], 4)

    def test_failed_calibration_does_not_overwrite_previous_result(self):
        self.file.write_text("cpu 1 4 28.000\n")
        self.assertEqual(self.tune(None, None), 1)
        self.assertEqual(draw.status()["fast_seconds"], 28)

    def test_malformed_or_linked_tuning_file_cannot_change_arguments(self):
        for bad in ("gpu 4 6 25.500\n", "gpu 1 8 25.500\n", "cpu 1 6 --arg\n"):
            self.file.write_text(bad)
            self.assertNotIn("fast_seconds", draw.status())
        self.file.unlink()
        other = self.home / "other"
        other.write_text("gpu 2 6 15.000\n")
        self.file.symlink_to(other)
        self.assertFalse(draw.status()["fast_gpu"])
