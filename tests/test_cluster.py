"""End-to-end cluster CLI and private pipes with a disposable GPU worker."""
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "desktop"))
from cluster_client import ClusterClient


STUB = """
import os
from pathlib import Path
import time

class GPUError(RuntimeError):
    pass

home = Path.home()

def probe():
    if (home / "mode").read_text() == "stalled-probe":
        time.sleep(30)
    for name in ("DISPLAY", "WAYLAND_DISPLAY", "EGL_PLATFORM", "LD_LIBRARY_PATH",
                 "LIBGL_ALWAYS_SOFTWARE", "MESA_LOADER_DRIVER_OVERRIDE", "GALLIUM_DRIVER"):
        assert name not in os.environ, name
    return dict(gpu="テスト用 GPU", vendor="Test vendor", gl="OpenGL ES 3.1")

def benchmark(seconds, progress):
    mode = (home / "mode").read_text()
    if mode == "error":
        raise GPUError("テスト用エラー")
    if mode == "crash":
        os._exit(42)
    if mode == "hang":
        (home / "worker.pid").write_text(str(os.getpid()))
    print("unrelated driver output", flush=True)
    progress(dict(probe(), elapsed=1, gflops=2.5))
    if mode == "hang":
        time.sleep(30)
    return dict(probe(), size=512, seconds=seconds, samples=seconds, first=2.5,
                last=1.5, peak=2.5, gflops=-1.0 if mode == "bad" else 2.0)
"""


class ClusterTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.state = self.home / ".local/state/aurora"
        self.history = self.state / "gpu-v1.json"
        self.mode = self.home / "mode"
        self.mode.write_text("ok")
        folder = self.home / "GPU runner"
        folder.mkdir()
        host = shutil.copy(ROOT / "compat/aurora_cluster.py", folder)
        (folder / "aurora_gpu.py").write_text(STUB)
        self.cmd = [sys.executable, "-I", "-B", host]
        self.env = dict(os.environ, HOME=str(self.home), DISPLAY=":42",
                        EGL_PLATFORM="test", LIBGL_ALWAYS_SOFTWARE="1",
                        MESA_LOADER_DRIVER_OVERRIDE="test", GALLIUM_DRIVER="test")
        self.bridge = self.home / "private"
        self.bridge.mkdir(mode=0o700)
        for name in ("reply", "request"):
            os.mkfifo(self.bridge / name, mode=0o600)

    def cli(self, *args, expected=0):
        result = subprocess.run([*self.cmd, *args], cwd=self.home, env=self.env,
                                capture_output=True, text=True, timeout=6)
        self.assertEqual(result.returncode, expected, result.stderr)
        return result

    def client(self):
        with patch.dict(os.environ, AURORA_CLUSTER=str(self.bridge)):
            client = ClusterClient()
            self.assertNotIn("AURORA_CLUSTER", os.environ)
        self.addCleanup(client.close)
        return client

    def start(self):
        self.server = subprocess.Popen([*self.cmd, "_serve", self.bridge], cwd=self.home,
                                       env=self.env, stdin=subprocess.DEVNULL)
        def stop():
            if self.server.poll() is None:
                self.server.terminate()
                try:
                    self.server.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self.server.kill()
                    self.server.wait(timeout=3)
                    self.fail("GPU host did not stop")
        self.addCleanup(stop)
        self.ui = self.client()

    def wait(self, status, **fields):
        deadline = time.monotonic() + 5
        last = None
        while time.monotonic() < deadline:
            self.assertIsNone(self.server.poll(), "GPU host exited")
            event = self.ui.poll()
            if event:
                last = event
                if event["status"] == status and all(event.get(k) == v for k, v in fields.items()):
                    return event
                allowed = ("running", "cancelled") if status == "ready" else ("running",)
                self.assertIn(event["status"], allowed, event)
            time.sleep(.01)
        self.fail(f"No {status} event, last event: {last}")

    def test_cli_and_private_rolling_history(self):
        self.assertIn("履歴", self.cli("history").stdout)
        self.assertIn("テスト用 GPU", self.cli("probe").stdout)
        self.assertFalse(self.history.exists())
        self.cli("quick", "extra", expected=2)
        self.cli("unknown", expected=2)
        for cmd in ("quick", "long", "quick", "long", "quick"):
            out = self.cli(cmd).stdout
            self.assertIn("2.50 GFLOPS", out)
            self.assertIn("2.00 GFLOPS", out)
            self.assertNotIn("driver output", out)
        self.assertEqual(stat.S_IMODE(self.history.stat().st_mode), 0o600)
        rows = json.loads(self.history.read_text())
        self.assertEqual([r["seconds"] for r in rows], [5, 30, 5, 30])
        self.assertEqual(self.cli("history").stdout.count("2.00 GFLOPS"), 4)
        self.assertNotIn("vendor", rows[0])
        self.assertNotIn("model", rows[0])
        self.history.write_text(json.dumps([None, dict(rows[0], gflops=True), rows[1]]))
        self.assertEqual(self.cli("history").stdout.count("2.00 GFLOPS"), 1)
        self.history.write_text("[broken")
        self.assertIn("履歴", self.cli("history").stdout)
        self.cli("quick")
        self.assertEqual(len(json.loads(self.history.read_text())), 1)

    def test_errors_and_crash_preserve_history(self):
        self.cli("quick")
        before = self.history.read_bytes()
        for mode in ("error", "crash", "bad"):
            with self.subTest(mode=mode):
                self.mode.write_text(mode)
                report = self.cli("long", expected=1)
                self.assertTrue(report.stderr)
                self.assertNotIn("Traceback", report.stderr)
                self.assertEqual(self.history.read_bytes(), before)
                if mode == "error":
                    self.assertIn("テスト用エラー", report.stderr)

    def test_bridge_lock_cancel_and_reuse(self):
        self.start()
        self.assertTrue(self.ui.send("probe"))
        self.assertEqual(self.wait("ready")["gpu"], "テスト用 GPU")
        self.assertFalse(self.ui.send("quick\nlong"))
        other = self.client()
        self.assertTrue(other.busy)
        self.assertFalse(other.send("cancel"))
        self.mode.write_text("hang")
        self.assertTrue(self.ui.send("long"))
        self.wait("running", target=30, elapsed=1, gflops=2.5)
        pid = int((self.home / "worker.pid").read_text())
        self.assertIn("測定中", self.cli("quick", expected=1).stderr)
        self.assertTrue(self.ui.send("cancel"))
        self.assertEqual(self.wait("cancelled")["history"], [])
        with self.assertRaises(ProcessLookupError):
            os.kill(pid, 0)
        self.assertFalse(self.history.exists())
        self.mode.write_text("ok")
        self.assertTrue(self.ui.send("quick"))
        event = self.wait("done", seconds=5, size=512)
        self.assertEqual(event["history"], json.loads(self.history.read_text()))
        self.ui.close()
        self.assertFalse(self.ui.send("quick"))
        self.ui = self.client()
        self.assertTrue(self.ui.send("probe"))
        self.assertEqual(self.wait("ready")["history"], event["history"])

    def test_probe_timeout_releases_lock(self):
        self.mode.write_text("stalled-probe")
        # Shorten just the parent timeout in this isolated interpreter.
        cmd = [*self.cmd[:-1], "-c",
               "import sys; sys.path.insert(0, sys.argv[1]); import aurora_cluster as host; "
               "host.TIMEOUT = .3; sys.exit(host.main(['probe']))",
               Path(self.cmd[-1]).parent]
        result = subprocess.run(cmd, env=self.env, cwd=self.home, timeout=5,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn("応答", result.stderr)
        self.mode.write_text("ok")
        self.cli("probe")
        self.assertFalse(self.history.exists())

    def test_desktop_shutdown_reaps_worker(self):
        self.start()
        self.mode.write_text("hang")
        self.assertTrue(self.ui.send("long"))
        self.wait("running", elapsed=1)
        pid = int((self.home / "worker.pid").read_text())
        self.server.terminate()
        self.assertEqual(self.server.wait(timeout=4), 0)
        with self.assertRaises(ProcessLookupError):
            os.kill(pid, 0)
        self.assertFalse(self.history.exists())

    def test_client_nonblocking_partial_and_invalid_messages(self):
        ui = self.client()
        self.assertIsNone(ui.poll())
        with (self.bridge / "reply").open("wb", buffering=0) as out:
            out.write(b'{"status":"rea')
            self.assertIsNone(ui.poll())
            out.write(b'dy"}\n{"status":"running"}\n[]\ninvalid\n{"status":"unknown"}\n')
            self.assertEqual(ui.poll(), {"status": "running"})
            self.assertIsNone(ui.poll())

    def test_reopening_window_immediately_after_cancellation(self):
        self.start()
        # A closing window cancels, and its replacement probes. Make sure
        # both commands reach the host as a single read in each state.
        pair = b"cancel\nprobe\n"
        self.assertEqual(os.write(self.ui.writer, pair), len(pair))
        self.assertEqual(self.wait("ready")["history"], [])
        self.mode.write_text("hang")
        self.assertTrue(self.ui.send("quick"))
        self.wait("running", target=5, elapsed=1)
        pid = int((self.home / "worker.pid").read_text())
        self.assertEqual(os.write(self.ui.writer, pair), len(pair))
        self.assertEqual(self.wait("ready")["history"], [])
        with self.assertRaises(ProcessLookupError):
            os.kill(pid, 0)
        self.assertFalse(self.history.exists())

    def test_invalid_endpoints_are_not_followed(self):
        for name in ("reply", "request"):
            endpoint = self.bridge / name
            endpoint.unlink()
            endpoint.write_text("unchanged")
            self.assertFalse(self.client().send("probe"))
            self.assertEqual(endpoint.read_text(), "unchanged")
            endpoint.unlink()
            endpoint.symlink_to("request" if name == "reply" else "reply")
            self.assertFalse(self.client().send("quick"))
            endpoint.unlink()
            os.mkfifo(endpoint, mode=0o600)
