"""Ensure the displayed factor measures the same verified work on each pass."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "compat"))
import aurora_compare as group
from aurora_cluster import encode, group_action


def peer(n):
    return dict(slot=n, ip=f"192.168.0.{n}", model=f"Child {n}", gpu="Test GPU",
                id=f"{n:032x}", pin=f"{n:064x}", token=f"{100+n:064x}")


class Fake:
    def __init__(self, n=0, delay=.001):
        self.info = dict(model=f"Node {n}", gpu="Fake")
        self.delay = delay
        self.work = []
        self.closed = False
        self.prepared = False

    def batch(self, start, count):
        if self.closed:
            raise AssertionError("closed")
        self.work.append((start, count))
        time.sleep(self.delay)
        return f"{start:064x}"

    def __enter__(self):
        return self

    def prepare(self):
        self.prepared = True

    def close(self):
        self.closed = True


class Comparisons(unittest.TestCase):
    def setUp(self):
        self.state = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(group, "STATE", self.state))
        self.events = []

    def execute(self, command):
        return group.execute(command, "Local", self.events.append)

    def test_replayed_work_and_result(self):
        group.save_state([peer(1), peer(2)], None)
        local, fast, slow = Fake(), Fake(1), Fake(2, .012)
        with patch.object(group, "Engine", return_value=local), \
                patch.object(group, "Remote", side_effect=[fast, slow]), \
                patch.object(group, "calibrated", return_value=128):
            answer = self.execute("compare")
        self.assertEqual(answer["status"], "compared")
        r = answer["result"]
        self.assertEqual(r["total"], 1024)
        work = [(x, 32) for x in range(0, 1024, 32)]
        self.assertEqual(work, local.work[:32])
        self.assertEqual(work, sorted(local.work[32:] + fast.work + slow.work))
        self.assertTrue(fast.prepared and slow.prepared and all(n.closed for n in (local, fast, slow)))
        self.assertAlmostEqual(r["speedup"], r["solo"] / r["team"])
        self.assertEqual([x["count"] for x in r["rows"]],
                         [(len(local.work)-32)*32, len(fast.work)*32, len(slow.work)*32])
        self.assertTrue(all(x["count"] for x in r["rows"]))
        self.assertEqual(set(x["phase"] for x in self.events), {"prepare", "solo", "team"})
        out = self.execute("nodes")
        self.assertEqual(r, out["last"])
        self.assertTrue(all(x["gflops"] > 0 for x in out["nodes"]))
        self.assertNotIn(b"token", encode(out))
        self.assertNotIn(b"pin", encode(out))
        self.assertNotIn(peer(1)["token"].encode(), encode(out))
        self.assertEqual(os.stat(self.state / "cluster-v1.json").st_mode & 0o777, 0o600)
        self.assertIsNone(self.execute("remove 1")["last"])
        self.assertEqual(self.execute("nodes")["nodes"][0]["slot"], 2)

    def test_failure_is_never_a_success(self):
        group.save_state([peer(1)], None)
        for failure in ("corrupt", "offline"):
            local, remote = Fake(), Fake(1)
            def bad(*args):
                if failure == "corrupt":
                    return "f" * 64
                raise group.LanError("offline")
            remote.batch = bad
            with patch.object(group, "Engine", return_value=local), \
                    patch.object(group, "Remote", return_value=remote), \
                    patch.object(group, "calibrated", return_value=20), \
                    self.assertRaises((group.CompareError, group.LanError)):
                self.execute("compare")
            self.assertTrue(local.closed and remote.closed)
            self.assertIsNone(self.execute("nodes")["last"])

    def test_slow_child_may_increase_duration(self):
        solo, expected, _ = group.trial([Fake()], 2, "solo", lambda *args: None)
        split, _, counts = group.trial([Fake(), Fake(1, .05)], 2, "team",
                                       lambda *args: None, expected)
        self.assertEqual(counts, [32, 32])
        self.assertLess(solo / split, 1)

    def test_registration_and_limits(self):
        with self.assertRaises(group.CompareError):
            self.execute("compare")
        for value in ["8.8.8.8", "::1", "localhost", "127.0.0.1", "192.168.1.2/16"]:
            with self.assertRaises(group.CompareError):
                self.execute("pair " + value)
        with patch.object(group, "local_worker_id", return_value=peer(1)["id"]):
            with self.assertRaises(group.CompareError):
                group.register([], peer(1))
        with self.assertRaises(group.CompareError):
            group.register([peer(1)], dict(peer(2), ip=peer(1)["ip"]))
        changed = group.register([peer(1)], dict(peer(1), ip=peer(2)["ip"]))
        self.assertEqual(len(changed), 1)
        self.assertEqual(changed[0]["ip"], peer(2)["ip"])
        group.save_state([peer(n) for n in range(1,8)], None)
        with self.assertRaises(group.CompareError):
            group.register(group.read_state()[0], peer(8))
        for value in ("nodes\ncompare", "worker", "pair 1.2.3.4\n", "remove 9", "remove 0", "pair ", "compare 5"):
            self.assertFalse(group_action(value))

    def test_coordinator_exclusion(self):
        ready, release = threading.Event(), threading.Event()
        def pair(ip, show):
            ready.set()
            if not release.wait(3):
                raise TimeoutError
            return peer(1)
        with patch.object(group, "pair", side_effect=pair), ThreadPoolExecutor(1) as pool:
            future = pool.submit(self.execute, "pair 192.168.0.1")
            self.assertTrue(ready.wait(2))
            try:
                with self.assertRaisesRegex(group.CompareError, "別の画面"):
                    self.execute("nodes")
            finally:
                release.set()
            self.assertEqual(future.result()["nodes"][0]["slot"], 1)
