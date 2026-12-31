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
        for width, height in ((560, 788), (320, 540), (300, 164), (650, 320), (1120, 1240), (1050, 1790)):
            with self.subTest(width=width, height=height):
                self.root.winfo_screenwidth.return_value = width
                self.root.winfo_screenheight.return_value = height
                a.resize(width, height)
                for widget in (a.editor, a.primary, a.copy, a.notice, a.title, a.canvas):
                    bounds = widget.place.call_args.kwargs
                    self.assertGreater(bounds["height"], 0)
                    self.assertGreater(bounds["width"], 0)
                    self.assertLessEqual(bounds["x"] + bounds["width"], width + 1)
                    self.assertLessEqual(bounds["y"] + bounds["height"], height + 1)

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
