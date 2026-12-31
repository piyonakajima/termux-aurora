"""Drive the Tk cluster view with synthetic local reports and no X server."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))
import cluster


DEVICE = dict(model="Test phone", android="15", ram_gb=11.2, gpu="Test GPU",
              vendor="Example", gl="OpenGL ES 3.2 Test driver build")
RESULT = dict(date="2026-12-30 19:15", gflops=456.3, first=493.4, last=421.5,
              peak=512.8, seconds=5.1, size=512, samples=15)


class TestClusterUI(unittest.TestCase):
    def setUp(self):
        self.clock = self.enterContext(patch("cluster.monotonic", return_value=100))
        self.tk = self.enterContext(patch("cluster.tk"))
        self.tk.Button.side_effect = lambda *a, **kw: Mock(invoke=kw["command"])
        self.root = self.tk.Tk.return_value
        self.canvas = self.tk.Canvas.return_value
        self.canvas.bbox.return_value = (0, 0, 120, 20)
        self.client = Mock(busy=False)
        self.client.send.return_value = True
        self.client.poll.return_value = None

    def open(self, width=1440, height=960):
        self.root.winfo_screenwidth.return_value = width
        self.root.winfo_screenheight.return_value = height
        self.view = cluster.Cluster(self.root, self.client)
        return self.view

    def reply(self, status, **fields):
        self.canvas.create_text.reset_mock()
        self.client.poll.return_value = dict(status=status, **fields)
        self.view.poll()
        self.client.poll.return_value = None
        return [c.kwargs["text"] for c in self.canvas.create_text.call_args_list]

    def test_initial_probe_and_last_result(self):
        view = self.open()
        self.root.title.assert_called_once_with("Aurora Cluster")
        self.client.send.assert_called_once_with("probe")
        self.root.after.assert_called_once_with(250, view.poll)
        labels = self.reply("ready", **DEVICE, history=[RESULT, {}, RESULT, RESULT, RESULT])
        for text in ("クラスタ管理", "この端末・1台", "Test phone", "Test GPU  Example",
                     "Android 15　RAM 11.2 GiB", "OpenGL ES 3.2", "前回の平均", "456.3", "測定履歴"):
            self.assertIn(text, labels)
        self.assertEqual(len(view.history), 3)
        self.assertIsNone(view.timer)
        view.close()
        self.client.send.assert_called_once_with("probe")

    def test_progress_completion_and_no_double_start(self):
        view = self.open()
        view.quick.invoke()
        self.client.send.assert_called_once_with("probe")
        self.assertNotIn("GFLOPS", self.reply("ready", **DEVICE, history=[]))
        view.quick.invoke()
        view.long.invoke()
        self.assertEqual(self.client.send.call_args_list, [call("probe"), call("quick")])
        self.reply("running", elapsed=0, target=5)
        labels = self.reply("running", target=5, elapsed=2.5, gflops=461.2)
        for text in ("Test phone", "計測中", "2.5 秒 / 5 秒", "50%", "461.2", "GFLOPS"):
            self.assertIn(text, labels)
        labels = self.reply("done", **RESULT, history=[RESULT])
        for text in ("今回の平均", "456.3", "最大", "512.8", "序盤", "493.4", "終盤", "421.5",
                     "5.1 秒　512 × 512　15 サンプル", RESULT["date"]):
            self.assertIn(text, labels)
        self.assertIsNone(view.timer)
        self.assertIsNone(view.action)

    def test_cancel_ignores_in_flight_progress_and_close_stops_active_run(self):
        view = self.open()
        self.reply("ready", **DEVICE)
        view.long.invoke()
        view.cancel.invoke()
        view.cancel.invoke()
        self.reply("running", elapsed=1, target=30)
        self.assertEqual(view.action, "cancel")
        self.assertIn("中止しました", self.reply("cancelled"))
        view.quick.invoke()
        view.close()
        self.assertEqual(self.client.send.call_args_list,
                         [call("probe"), call("long"), call("cancel"), call("quick"), call("cancel")])
        self.root.after_cancel.assert_called_once_with(self.root.after.return_value)
        self.root.destroy.assert_called_once()

    def test_missing_connection_and_error_recovery(self):
        self.client.send.return_value = False
        view = self.open()
        self.assertIn("Termux", view.report["error"])
        self.root.after.assert_not_called()
        self.client.send.return_value = True
        view.retry.invoke()
        self.assertIn("GPU を使えません。", self.reply("error", error="GPU を使えません。"))
        view.retry.invoke()
        self.reply("ready", **DEVICE)
        view.quick.invoke()
        self.assertIn("測定できません", self.reply("done", gflops=44))

    def test_timeout_measures_silence_not_total_duration(self):
        view = self.open()
        self.reply("ready", **DEVICE)
        view.long.invoke()
        self.clock.return_value += 15
        self.reply("running", target=30, elapsed=15, gflops=452)
        self.clock.return_value += 10
        view.poll()
        self.assertEqual(view.action, "long")
        self.clock.return_value += cluster.TIMEOUT
        view.poll()
        self.client.send.assert_called_with("cancel")
        self.assertIn("応答", view.report["error"])
        self.assertIsNone(view.timer)
        view.retry.invoke()
        self.reply("cancelled")
        self.assertEqual(view.action, "probe")
        self.clock.return_value += cluster.TIMEOUT
        view.poll()
        self.client.send.assert_called_with("probe")
        self.assertIn("応答", view.report["error"])

    def test_fold_and_rotated_controls_stay_in_view(self):
        view = self.open()
        self.reply("ready", **DEVICE, history=[RESULT])
        for w, h in ((320, 640), (1080, 2400), (2208, 1768), (960, 320)):
            with self.subTest(width=w):
                self.root.winfo_screenwidth.return_value = w
                self.root.winfo_screenheight.return_value = h
                view.configured(Mock(widget=self.root, width=w-20, height=h-170))
                end = 0
                for button in (view.quick, view.long):
                    pos = button.place.call_args.kwargs
                    self.assertGreater(pos["x"], end)
                    end = pos["x"] + pos["width"]
                    self.assertLess(end, w-20)
                    self.assertGreaterEqual(pos["height"], 44)
                    self.assertGreater(pos["y"], view.height)
                    self.assertLess(pos["y"] + pos["height"], h-170)
        self.assertTrue(view.scroll.place.called)

    def test_duplicate_does_not_open_or_send(self):
        self.client.busy = True
        with patch("cluster.ClusterClient", return_value=self.client):
            cluster.main()
        self.tk.Tk.assert_not_called()
        self.client.send.assert_not_called()
        self.client.close.assert_called_once()
