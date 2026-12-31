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

    def comparison_view(self, nodes=None, last=None, width=1440, height=960):
        self.open(width, height)
        self.reply("ready", **DEVICE, history=[RESULT])
        page = self.view.comparison
        page.open.invoke()
        self.client.send.assert_called_with("nodes")
        labels = self.reply("nodes", nodes=nodes or [], last=last)
        self.assertIn("分散比較", labels)
        return page, labels

    def test_compare_register_private_wifi_address_then_remove_stable_slot(self):
        page, labels = self.comparison_view()
        self.assertIn("bash start.sh cluster worker", labels)
        self.assertEqual(page.start.configure.call_args_list[-2].kwargs["state"], "disabled")
        page.start.invoke()
        self.client.send.assert_called_with("nodes")
        page.add.invoke()
        page.ip.focus_set.assert_called_once()
        for ip in ("example.org", "127.0.0.1", "8.8.8.8", "::1", "10.0.0.4\nremove 1"):
            page.ip.get.return_value = ip
            page.register.invoke()
            self.assertIn("IPv4", page.notice)
            self.client.send.assert_called_with("nodes")
        page.ip.get.return_value = " 192.168.1.8 "
        page.register.invoke()
        self.client.send.assert_called_with("pair 192.168.1.8")
        self.assertIn("01234567", self.reply("pairing", code="01234567"))
        self.clock.return_value += 58
        self.view.poll()
        self.assertEqual(self.view.action, "pair")
        labels = self.reply("nodes", nodes=[NODE])
        self.assertNotIn("01234567", labels)
        self.assertIn(NODE["ip"], labels)
        self.assertEqual(page.start.configure.call_args_list[-2].kwargs["state"], "normal")
        page.detach[5].invoke()
        self.assertEqual(page.mode, "remove")
        page.back.invoke()
        self.client.send.assert_called_with("pair 192.168.1.8")
        page.detach[5].invoke()
        page.remove.invoke()
        self.client.send.assert_called_with("remove 5")
        self.assertIn("登録を解除しました。", self.reply("nodes", nodes=[]))
        page.back.invoke()
        self.assertFalse(page.active)
        self.assertEqual(self.view.history, [RESULT])

    def test_comparison_shows_equal_work_progress_and_slowdown(self):
        page, labels = self.comparison_view([NODE], COMPARISON)
        for text in ("前回の結果", "1.50 倍", "2.00 秒短縮", "4.00 秒", "6.00 秒", "2台",
                     "1,024 回", "512 回", "480.5 GFLOPS", "125.0 GFLOPS"):
            self.assertIn(text, labels)
        page.start.invoke()
        self.client.send.assert_called_with("compare")
        for phase, amount, total, label in (("prepare", 1, 2, "1 / 2 台"), ("solo", 32, 1536, "32 / 1,536 回"),
                                            ("team", 768, 1536, "50%")):
            self.clock.return_value += 9
            self.assertIn(label, self.reply("comparing", phase=phase, completed=amount, total=total, elapsed=1.6))
            self.assertEqual(self.view.action, "compare")
        slower = dict(COMPARISON, speedup=.75, team=8)
        labels = self.reply("compared", result=slower)
        for text in ("今回の結果", "0.75 倍", "2.00 秒増加"):
            self.assertIn(text, labels)
        self.assertIsNone(self.view.timer)
        self.assertEqual(self.view.history, [RESULT])
        self.assertEqual(page.last, slower)

    def test_comparison_timeout_cancel_and_stale_replies(self):
        page, _ = self.comparison_view([NODE], COMPARISON)
        page.add.invoke()
        page.ip.get.return_value = NODE["ip"]
        page.register.invoke()
        self.reply("pairing", code="12345678")
        self.clock.return_value += 76
        self.view.poll()
        self.client.send.assert_called_with("cancel")
        self.assertIn("応答", page.notice)
        self.assertNotIn("code", page.event)
        page.back.invoke()
        page.start.invoke()
        self.view.cancel.invoke()
        self.client.send.assert_called_with("cancel")
        self.reply("comparing", phase="team", completed=32, total=64)
        self.assertEqual(self.view.action, "cancel")
        labels = self.reply("cancelled")
        self.assertIn("前回の結果", labels)
        self.assertIn("中止しました。", labels)
        page.start.invoke()
        self.reply("error", error="子機に接続できません。")
        self.assertEqual(page.last, COMPARISON)
        page.start.invoke()
        self.assertIn("比較結果を読み取れませんでした。", self.reply("compared", result=dict(COMPARISON, total=9999)))
        page.start.invoke()
        self.view.close()
        self.client.send.assert_called_with("cancel")

    def test_comparison_cover_layout_and_bad_list_recovery(self):
        page, _ = self.comparison_view([NODE, NODE], width=320, height=640)
        self.assertIsNone(page.nodes)
        self.assertIn("情報を読み取れません", page.notice)
        page.refresh.invoke()
        self.reply("nodes", nodes=[dict(NODE, slot=i, ip=f"192.168.1.{i}") for i in range(1, 8)])
        self.assertEqual(len(page.nodes), 7)
        self.assertTrue(self.view.scroll.place.called)
        end = 0
        for button in (page.back, page.add, page.start):
            pos = button.place.call_args.kwargs
            self.assertGreater(pos["x"], end)
            end = pos["x"] + pos["width"]
            self.assertLess(end, 300)
            self.assertGreaterEqual(pos["width"], 80)
            self.assertGreaterEqual(pos["height"], 44)
            self.assertGreater(pos["y"], self.view.height)
        page.add.invoke()
        page.ip.get.return_value = NODE["ip"]
        page.register.invoke()
        self.reply("pairing", code="bad")
        self.client.send.assert_called_with("cancel")
        self.assertIn("確認コード", page.notice)


NODE = dict(model="子機", ip="192.168.1.8", gpu="GPU 2", slot=5, gflops=0)
COMPARISON = dict(date="2026-12-31 15:00", total=1536, solo=6, team=4, speedup=1.5,
                  rows=[dict(model="Test phone", gpu="Test GPU", ip="", gflops=480.5, count=1024),
                        dict(NODE, gflops=125, count=512)])
