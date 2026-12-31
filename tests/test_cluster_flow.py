"""Exercise the actual desktop pipes, coordinator, TLS and child console together."""
import os
from pathlib import Path
import select
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "desktop"))
from cluster_client import ClusterClient

# Only the GPU and address binding are synthetic. Never open a LAN listener.
GPU = """
from pathlib import Path
import time
class BatchError(Exception):
    pass
class Engine:
    def __enter__(self):
        self.info = dict(gpu='Fake GPU')
        return self
    def __exit__(self, *_):
        self.close()
    def close(self):
        pass
    def batch(self, start, count):
        assert count == 32
        time.sleep(.002)
        return f'{start:064x}'
"""


class Flow(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        folder = self.home / "compat"
        folder.mkdir()
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        for name in ("aurora_cluster", "aurora_lan", "aurora_compare"):
            shutil.copy(ROOT / f"compat/{name}.py", folder)
        (folder / "aurora_batch.py").write_text(GPU)
        with (folder / "aurora_lan.py").open("a") as f:
            f.write(f"""
PORT = {port}
def private_ip(value):
    assert value in ("192.168.1.8", "127.0.0.1")
    return "127.0.0.1"
def _worker_info():
    return dict(model="Test child", gpu="Fake GPU", gl="ES 3.2", vendor="Fake")
""")
        for pipe in ("request", "reply"):
            os.mkfifo(self.home / pipe)
        cmd = [sys.executable, "-I", "-B", str(folder / "aurora_cluster.py")]
        self.child = self.launch([*cmd, "worker", "192.168.1.8"], "child")
        self.assertTrue(select.select([self.child.stdout], [], [], 6)[0])
        self.assertIn("Test child", self.child.stdout.readline())
        self.server = self.launch([*cmd, "_serve", str(self.home)], "parent")
        with patch.dict(os.environ, AURORA_CLUSTER=str(self.home)):
            self.ui = ClusterClient()
        self.addCleanup(self.ui.close)

    def launch(self, argv, name):
        home = self.home / name
        home.mkdir()
        proc = subprocess.Popen(argv, env=dict(os.environ, HOME=str(home)), stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, text=True)
        def finish():
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=5)
            proc.stdin.close()
            proc.stdout.close()
        self.addCleanup(finish)
        return proc

    def reply(self, *statuses):
        deadline = time.monotonic() + 25
        while time.monotonic() < deadline:
            event = self.ui.poll()
            if event:
                self.assertNotIn("token", str(event))
                self.assertNotIn("pin", str(event))
                if event["status"] in statuses:
                    return event
                self.assertEqual(event["status"], "comparing", event)
            time.sleep(.02)
        self.fail(f"Missing {statuses}")

    def test_pair_cancel_compare_recall_and_disconnect(self):
        self.assertTrue(self.ui.send("nodes"))
        self.assertEqual(self.reply("nodes")["nodes"], [])
        self.assertTrue(self.ui.send("pair 192.168.1.8"))
        code = self.reply("pairing")["code"]
        print(code, file=self.child.stdin, flush=True)
        self.assertEqual(self.reply("nodes")["nodes"][0]["model"], "Test child")
        self.assertTrue(self.ui.send("compare"))
        self.reply("comparing")
        self.assertTrue(self.ui.send("cancel"))
        self.reply("cancelled")
        self.assertTrue(self.ui.send("nodes"))
        self.assertIsNone(self.reply("nodes")["last"])
        self.assertTrue(self.ui.send("compare"))
        result = self.reply("compared")["result"]
        self.assertEqual(len(result["rows"]), 2)
        self.assertEqual(result["total"], sum(row["count"] for row in result["rows"]))
        self.assertAlmostEqual(result["speedup"], result["solo"] / result["team"])
        self.assertTrue(self.ui.send("compare"))
        self.reply("comparing")
        self.child.terminate()
        self.child.wait(timeout=4)
        self.reply("error")
        self.assertTrue(self.ui.send("nodes"))
        self.assertEqual(self.reply("nodes")["last"], result)
        self.assertTrue(self.ui.send("remove 1"))
        self.assertEqual(self.reply("nodes")["nodes"], [])
