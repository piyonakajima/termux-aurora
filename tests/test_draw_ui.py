"""Drive the Fold drawing controls with a simulated Termux client."""
import base64
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import Mock, call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))
import draw

# Single transparent pixel for testing preview transport and saving.
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk"
                       "+A8AAQUBAScY42YAAAAASUVORK5CYII=")
NAME = "Aurora-20270101-091552-12345678.png"


class DrawingUI(unittest.TestCase):
    def setUp(self):
        self.now = self.enterContext(patch("draw.monotonic", return_value=100))
        self.tk = self.enterContext(patch("draw.tk"))
        self.tk.Button.side_effect = lambda *a, **kw: Mock(invoke=kw["command"])
        self.tk.Label.side_effect = lambda *a, **kw: Mock()
        self.preview = self.enterContext(patch("draw.preview"))
        self.root = self.tk.Tk.return_value
        self.root.winfo_screenwidth.return_value = 1440
        self.root.winfo_screenheight.return_value = 960
        self.client = Mock(busy=False)
        self.client.send.return_value = True
        self.app = draw.Draw(self.root, self.client)
        self.app.editor.get.return_value = draw.EXAMPLE

    def feed(self, *events):
        self.client.poll.return_value = events
        self.app.poll()

    def ready(self):
        self.feed(dict(status="ready"))

    def generate(self):
        self.ready()
        self.app.primary.invoke()
        self.client.send.assert_called_with("ask", draw.EXAMPLE)
        self.assertEqual(self.app.action, "ask")

    def test_initial_setup_copy_retry(self):
        a = self.app
        self.root.title.assert_called_once_with("Aurora Draw")
        a.editor.insert.assert_called_once_with("1.0", draw.EXAMPLE)
        self.client.send.assert_called_once_with("status")
        self.feed(dict(status="missing"))
        self.assertFalse(a.connected)
        a.copy.invoke()
        self.root.clipboard_append.assert_called_once_with("aurora draw setup")
        a.primary.invoke()
        self.assertEqual(self.client.send.call_args_list, [call("status"), call("status")])
        self.ready()
        self.assertTrue(a.connected)
        self.assertFalse(a.missing)
        self.assertIsNone(a.timer)

    def test_paste_is_user_initiated_and_replaces_the_whole_prompt_once(self):
        a = self.app
        self.ready()
        self.root.clipboard_get.assert_not_called()
        self.root.clipboard_get.return_value = "  winter lake\r\nnight "
        a.paste.invoke()
        self.root.clipboard_get.assert_called_once_with()
        a.editor.replace.assert_called_once_with("1.0", "end-1c", "winter lake\nnight")
        a.editor.bind.assert_any_call("<Control-v>", a.paste_prompt)
        a.editor.bind.assert_any_call("<<Paste>>", a.paste_prompt)
        self.assertEqual(a.paste_prompt(None), "break")
        self.assertEqual(a.editor.replace.call_count, 2)
        a.editor.insert.assert_called_once_with("1.0", draw.EXAMPLE)
        self.client.send.assert_called_once_with("status")
        a.submit()
        self.root.clipboard_get.reset_mock()
        a.paste.invoke()
        self.root.clipboard_get.assert_not_called()

    def test_bad_clipboard_never_replaces_or_logs_prompt(self):
        self.ready()
        a = self.app
        for data in (None, " ", "private\0text", "private<lora>", "文" * 401, "\ud800"):
            self.root.clipboard_get.return_value = data
            self.assertEqual(a.paste_prompt(), "break")
            self.assertNotIn("private", a.notice.configure.call_args.kwargs["text"])
        self.root.clipboard_get.side_effect = draw.TclError("private")
        a.paste.invoke()
        self.assertIn("Termux:X11", a.notice.configure.call_args.kwargs["text"])
        a.editor.replace.assert_not_called()
        self.client.send.assert_called_once_with("status")

    def test_missing_gpu_setup_does_not_block_cpu(self):
        self.ready()
        a = self.app
        a.options["gpu"].invoke()
        a.submit()
        self.client.send.assert_called_once_with("status")
        a.copy.invoke()
        self.root.clipboard_append.assert_called_once_with("aurora draw setup --gpu")
        a.options["cpu"].invoke()
        a.options[256].invoke()
        a.primary.invoke()
        self.client.send.assert_called_with("low", draw.EXAMPLE)
        self.feed(dict(status="done", png=PNG, filename=NAME, backend="cpu", size=256))
        a.options["compare"].invoke()
        a.primary.invoke()
        self.client.send.assert_called_with("status")
        self.feed(dict(status="ready", gpu=True))
        self.assertFalse(a.needs_gpu)
        a.primary.invoke()
        self.client.send.assert_called_with("mini", draw.EXAMPLE)

    def test_gpu_preview_cancel_and_full_size(self):
        self.feed(dict(status="ready", gpu=True))
        a = self.app
        a.primary.invoke()
        self.client.send.assert_called_with("gpu", draw.EXAMPLE)
        a.options[256].invoke()
        a.options["cpu"].invoke()
        self.assertEqual((a.size, a.processor), (512, "gpu"))
        a.primary.invoke()
        self.client.send.assert_called_with("cancel")
        self.feed(dict(status="cancelled"))
        a.options[256].invoke()
        a.submit()
        self.client.send.assert_called_with("glow", draw.EXAMPLE)
        self.feed(dict(status="done", png=PNG, filename=NAME, backend="gpu", size=256,
                       elapsed=20, device="Adreno", seed=770))
        self.assertIn("Adreno", a.notice.configure.call_args.kwargs["text"])

    def test_fast_setup_copy_recheck_and_gpu_choice(self):
        self.feed(dict(status="ready", gpu=True, fast=False))
        a = self.app
        self.assertEqual((a.preset, a.processor), (512, "gpu"))
        a.options["fast"].invoke()
        self.assertEqual(a.size, 512)
        a.submit()
        self.client.send.assert_called_once_with("status")
        self.assertEqual(a.primary.configure.call_args.kwargs["text"], "再確認")
        self.assertIn("aurora draw setup --fast",
                      [c.kwargs["text"] for c in a.canvas.create_text.call_args_list[-3:]])
        a.copy.invoke()
        self.root.clipboard_append.assert_called_once_with("aurora draw setup --fast")
        a.primary.invoke()
        self.client.send.assert_called_with("status")
        self.feed(dict(status="ready", gpu=True, fast=True, fast_steps=2, fast_gpu=True))
        self.assertIsNone(a.setup_command)
        self.assertEqual((a.preset, a.processor), ("fast", "gpu"))
        self.assertIn("CPU描画＋GPU復元", a.mode.configure.call_args.kwargs["text"])
        self.assertIn("2ステップ", a.mode.configure.call_args.kwargs["text"])
        a.primary.invoke()
        self.client.send.assert_called_with("fgpu", draw.EXAMPLE)
        self.assertIn("CPU描画＋GPU復元", a.canvas.create_text.call_args_list[-3].kwargs["text"])
        self.feed(dict(status="done", backend="gpu", profile="decode", fast=True, steps=2,
                       elapsed=31.03, target_met=False, png=PNG, filename=NAME, seed=123))
        notice = a.notice.configure.call_args.kwargs["text"]
        for text in ("31.03秒", "2ステップ", "30秒超過", "123"):
            self.assertIn(text, notice)
        self.assertNotIn("30秒以内", notice)

    def test_fast_selects_measured_cpu_and_shows_end_to_end_result(self):
        a = self.app
        self.feed(dict(status="ready", gpu=True, fast=True, fast_steps=1, fast_gpu=False))
        self.assertEqual((a.preset, a.size, a.processor), ("fast", 512, "cpu"))
        self.assertIn("30秒以内が目標", a.notice.configure.call_args.kwargs["text"])
        self.assertIn("標準より細部", a.notice.configure.call_args.kwargs["text"])
        self.assertIn("1ステップ", a.mode.configure.call_args.kwargs["text"])
        a.primary.invoke()
        self.client.send.assert_called_with("fast", draw.EXAMPLE)
        a.options[256].invoke()
        self.assertEqual(a.preset, "fast")
        self.feed(dict(status="done", backend="cpu", fast=True, steps=1, png=PNG,
                       filename=NAME, elapsed=30, target_met=True, seed=42))
        notice = a.notice.configure.call_args.kwargs["text"]
        for text in ("30.00秒", "1ステップ", "30秒以内"):
            self.assertIn(text, notice)
        a.options[512].invoke()
        self.assertIn("4ステップ", a.mode.configure.call_args.kwargs["text"])
        a.primary.invoke()
        self.client.send.assert_called_with("gpu", draw.EXAMPLE)

    def test_fast_cpu_only_and_explicit_compare(self):
        a = self.app
        self.feed(dict(status="ready", gpu=False, fast=True, fast_steps=2, fast_gpu=False))
        a.submit()
        self.client.send.assert_called_with("fast", draw.EXAMPLE)
        a.escape(None)
        self.client.send.assert_called_with("cancel")
        self.feed(dict(status="cancelled"))
        a.options["compare"].invoke()
        a.copy.invoke()
        self.root.clipboard_append.assert_called_once_with("aurora draw setup --gpu")
        a.primary.invoke()
        self.feed(dict(status="ready", gpu=True, fast=True, fast_steps=2, fast_gpu=True))
        a.primary.invoke()
        self.client.send.assert_called_with("fbench", draw.EXAMPLE)
        self.assertEqual(a.deadline, self.now.return_value + draw.TIMEOUT["bench"])
        self.feed(dict(status="done", backend="gpu", profile="decode", fast=True, steps=2,
                       png=PNG, filename=NAME, cpu_seconds=39, gpu_seconds=26, speedup=1.5,
                       elapsed=26, seed=77))
        self.assertIn("1.50 倍速", a.measurement[0])
        self.assertIn("CPU描画＋GPU復元", a.measurement[1])
        self.assertNotIn("30秒", a.notice.configure.call_args.kwargs["text"])
        self.assertEqual(set(draw.DrawClient.text_actions), draw.JOBS)

    def test_progress_and_benchmark(self):
        a = self.app
        self.feed(dict(status="ready", gpu=True))
        a.options["compare"].invoke()
        a.primary.invoke()
        self.client.send.assert_called_with("bench", draw.EXAMPLE)
        def visible():
            return " ".join(c.kwargs["text"] for c in a.canvas.create_text.call_args_list[-4:])
        self.assertIn("残り時間を計測中", visible())
        self.now.return_value += 60
        self.feed(dict(status="progress", run=1, runs=2, backend="cpu", percent=50, eta=60,
                       message="描画中"))
        self.assertIn("50%", visible())
        self.assertIn("残り 約 01:00", visible())
        self.now.return_value += 15
        self.feed()
        self.assertIn("残り 約 00:45", visible())
        self.now.return_value += 60
        self.feed()
        self.assertIn("再計算中", visible())
        self.feed(dict(status="loading", run=2, runs=2, backend="gpu", cpu_seconds=135))
        self.assertIn("2 / 2", visible())
        self.assertIn("135.0 秒", visible())
        self.assertIn("残り時間を計測中", visible())
        self.feed(dict(status="done", backend="gpu", filename=NAME, png=PNG, cpu_seconds=135,
                       gpu_seconds=45, speedup=3, elapsed=45, seed=42, device="Adreno"))
        self.assertIn("3.00 倍速", visible())
        self.assertIn("45.0 秒", visible())
        self.assertEqual(a.png, PNG)
        a.submit()
        self.assertIsNone(a.measurement)
        self.feed(dict(status="error", message="GPU を使用できません。", cpu_seconds=135))
        self.assertIn("135.0 秒", a.notice.configure.call_args.kwargs["text"])
        self.assertIsNone(a.measurement)

    def test_speedup_does_not_assume_gpu_is_faster(self):
        event = dict(cpu_seconds=42, gpu_seconds=84, speedup=.5)
        verdict, times = draw.comparison(event)
        self.assertIn("CPU が速い", verdict)
        self.assertIn("0.50 倍速", verdict)
        self.assertIn("42.0 秒", times)
        self.assertIn("84.0 秒", times)
        for line in draw.comparison(dict(event, profile="mixed")):
            self.assertIn("GPU＋CPU", line)
        self.assertIn("CPU描画＋GPU復元", draw.comparison(dict(event, profile="decode"))[1])
        for key, value in (("speedup", 2), ("gpu_seconds", 0), ("cpu_seconds", float("nan")),
                           ("gpu_seconds", None), ("speedup", float("inf"))):
            self.assertIsNone(draw.comparison(dict(event, **{key: value})))

    def test_512_render_retry_labels_gpu_decoding_and_total_time(self):
        self.feed(dict(status="ready", gpu=True))
        self.app.primary.invoke()
        before = self.app.deadline
        self.now.return_value += 56
        self.feed(dict(status="loading", profile="decode", retry=True, message="再試行"))
        self.assertGreater(self.app.deadline, before)
        title = self.app.canvas.create_text.call_args_list[-3].kwargs["text"]
        self.assertIn("CPU描画＋GPU復元", title)
        self.feed(dict(status="done", backend="gpu", profile="decode", retried=True,
                       filename=NAME, png=PNG, elapsed=123.4, seed=42, device="Adreno"))
        notice = self.app.notice.configure.call_args.kwargs["text"]
        self.assertIn("再試行込み 123.4 秒", notice)
        self.assertIn("CPU描画＋GPU復元", notice)

    def test_prompt_boundaries_and_one_request_at_a_time(self):
        self.ready()
        a = self.app
        for bad in ("", "\n  ", "文" * 401, "a" * 1201, "a\0b"):
            a.editor.get.return_value = bad
            a.submit()
            self.assertIsNone(a.action)
        self.client.send.assert_called_once_with("status")
        a.editor.get.return_value = "e" * 1200
        self.assertEqual(a.submit(), "break")
        self.client.send.assert_called_with("ask", "e" * 1200)
        a.submit()
        self.assertEqual(self.client.send.call_count, 2)
        self.feed(dict(status="error", message="もう一度お試しください。"))
        self.assertIsNone(a.timer)
        a.editor.delete.assert_not_called()
        self.assertTrue(a.connected)

    def test_long_render_then_copy_and_resize(self):
        a = self.app
        self.generate()
        self.now.return_value += 235
        self.feed(dict(status="loading", message="準備中"), dict(status="progress", message="1 / 4"))
        self.assertEqual(a.seconds, 235)
        self.assertEqual(a.notice.configure.call_args.kwargs["text"], "1 / 4")
        self.now.return_value += 30
        self.feed(dict(status="done", png=PNG, filename=NAME, elapsed=265.2, seed=6700))
        self.preview.assert_called_once()
        self.assertEqual(self.preview.call_args.args[0], PNG)
        self.assertIn("265.2", a.notice.configure.call_args.kwargs["text"])
        self.assertIn("6700", a.notice.configure.call_args.kwargs["text"])
        self.assertIsNone(a.timer)
        a.resize(320, 540)
        a.render()
        self.assertLessEqual(self.preview.call_args.args[1], 320)
        with patch("draw.save_copy", side_effect=[OSError(), Path(NAME)]) as save:
            a.copy.invoke()
            self.assertFalse(a.copied)
            a.copy.invoke()
            self.assertTrue(a.copied)
            save.assert_called_with(NAME, PNG)
            a.copy.invoke()
            self.assertEqual(save.call_count, 2)

    def test_cancel_ignores_stale_event_and_preserves_previous_picture(self):
        a = self.app
        self.generate()
        self.feed(dict(status="done", png=PNG, filename=NAME))
        a.submit()
        a.escape(None)
        self.client.send.assert_called_with("cancel")
        self.feed(dict(status="progress", message="late"), dict(status="cancelled"),
                  dict(status="done", png=PNG, filename="late.png"))
        self.assertIsNone(a.action)
        self.assertEqual(a.filename, NAME)
        a.submit()
        a.close()
        self.client.send.assert_called_with("close")
        self.client.close.assert_called_once()
        self.root.after_cancel.assert_called_once()
        self.root.destroy.assert_called_once()

    def test_invalid_preview_not_saved(self):
        self.generate()
        self.feed(dict(status="done", png=b"not an image", filename=NAME))
        self.preview.assert_not_called()
        self.assertIsNone(self.app.png)
        huge = PNG[:16] + (4096).to_bytes(4, "big") + PNG[20:]
        self.assertFalse(draw.png_header(huge))

    def test_timeout_disconnect_and_retry(self):
        self.generate()
        self.now.return_value += draw.TIMEOUT["ask"] + 1
        self.feed()
        self.client.send.assert_called_with("cancel")
        self.assertIsNone(self.app.timer)
        self.assertFalse(self.app.connected)
        self.app.primary.invoke()
        self.feed(dict(status="cancelled"))
        self.assertEqual(self.app.action, "status")
        self.ready()
        self.client.send.return_value = False
        self.app.submit()
        self.assertFalse(self.app.connected)
        self.assertIsNone(self.app.action)

    def test_fold_and_keyboard_bounds(self):
        self.ready()
        a = self.app
        a.options["fast"].invoke()
        for width, height in ((560, 788), (320, 540), (300, 164), (478, 500),
                              (650, 320), (1120, 1240), (1050, 1790)):
            with self.subTest(width=width, height=height):
                self.root.winfo_screenwidth.return_value = width
                self.root.winfo_screenheight.return_value = height
                a.resize(width, height)
                for widget in (a.editor, a.paste, a.primary, a.copy, a.notice, a.title, a.canvas, *a.options.values()):
                    bounds = widget.place.call_args.kwargs
                    self.assertGreater(bounds["height"], 0)
                    self.assertGreater(bounds["width"], 0)
                    self.assertLessEqual(bounds["x"] + bounds["width"], width + 1)
                    self.assertLessEqual(bounds["y"] + bounds["height"], height + 1)
                paste = a.paste.place.call_args.kwargs
                editor = a.editor.place.call_args.kwargs
                self.assertTrue(paste["y"] + paste["height"] <= editor["y"] or
                                editor["x"] + editor["width"] <= paste["x"])
                for button in a.options.values():
                    box = button.place.call_args.kwargs
                    self.assertLessEqual(box["y"] + box["height"], a.canvas.place.call_args.kwargs["y"])
                sizes = [a.options[k].place.call_args.kwargs for k in (256, "fast", 512)]
                for left, right in zip(sizes, sizes[1:]):
                    self.assertLessEqual(left["x"] + left["width"], right["x"])

    def test_copy_rejects_untrusted_paths_and_collisions(self):
        with tempfile.TemporaryDirectory() as directory, patch("draw.Path.home", return_value=Path(directory)):
            root = Path(directory)
            for name in ("../outside.png", "sub/x.png", "/tmp/x.png", "bad.txt", ".png"):
                with self.assertRaises(ValueError):
                    draw.save_copy(name, PNG)
            (root / "Pictures").symlink_to(root)
            with self.assertRaises(ValueError):
                draw.save_copy(NAME, PNG)
            (root / "Pictures").unlink()
            with patch("draw.os.fsync", side_effect=OSError()):
                with self.assertRaises(OSError):
                    draw.save_copy(NAME, PNG)
            self.assertFalse((root / "Pictures/Aurora" / NAME).exists())
            path = draw.save_copy(NAME, PNG)
            self.assertEqual(path, root / "Pictures/Aurora" / NAME)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            with self.assertRaises(FileExistsError):
                draw.save_copy(NAME, b"other")
            self.assertEqual(path.read_bytes(), PNG)
