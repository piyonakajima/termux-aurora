"""Drive the local chat controls without an installed model or X11 server."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))
import qwen


class ChatUI(unittest.TestCase):
    def setUp(self):
        self.now = self.enterContext(patch("qwen.monotonic", return_value=100))
        self.tk = self.enterContext(patch("qwen.tk"))
        self.tk.Button.side_effect = lambda *a, **kw: Mock(invoke=kw["command"])
        self.tk.Text.side_effect = [Mock(), Mock()]
        self.tk.Label.side_effect = [Mock(), Mock(), Mock()]
        self.root = self.tk.Tk.return_value
        self.root.winfo_screenwidth.return_value = 1440
        self.root.winfo_screenheight.return_value = 960
        self.client = Mock(busy=False)
        self.client.send.return_value = True
        self.chat = qwen.Chat(self.root, self.client)
        self.chat.log.yview.return_value = (0, 1)
        self.chat.editor.get.return_value = ""

    def feed(self, *events):
        self.client.poll.return_value = events
        self.chat.poll()

    def ready(self):
        self.feed(dict(status="ready", model="Qwen3.5-2B", backend="CPU"))

    def ask(self):
        self.chat.editor.get.return_value = " テストの\n質問 "
        self.assertEqual(self.chat.submit(), "break")
        self.client.send.assert_called_with("ask", "テストの\n質問")

    def test_install_note_retry_and_copy(self):
        c = self.chat
        self.root.title.assert_called_once_with("Aurora Qwen")
        self.client.send.assert_called_once_with("status")
        self.feed(dict(status="missing", message="モデルがありません。"))
        c.copy.invoke()
        self.root.clipboard_append.assert_called_once_with("aurora llm setup")
        self.assertFalse(c.connected)
        c.primary.invoke()
        self.assertEqual(self.client.send.call_args_list, [call("status"), call("status")])
        self.ready()
        self.assertTrue(c.connected)
        self.assertFalse(c.missing)
        self.assertIn("CPU", c.mode.configure.call_args.kwargs["text"])
        self.assertIsNone(c.timer)

    def test_stream_as_text_and_clear(self):
        self.ready()
        c = self.chat
        self.ask()
        c.submit()
        self.assertEqual(len(self.client.send.call_args_list), 2)
        self.feed(dict(status="loading", message="準備中"), dict(status="delta", text="そのまま\n"))
        self.assertEqual(c.action, "ask")
        self.feed(dict(status="delta", text="$(false)"), dict(status="done", tps=31.5, elapsed=1.3,
                                                               truncated=True, tokens=41))
        self.assertIsNone(c.timer)
        self.assertEqual(c.answer, "そのまま\n$(false)")
        self.assertIn("31.5", c.note)
        self.assertIn("41", c.note)
        self.assertIn("長さの上限", c.log.insert.call_args.args[1])
        self.root.clipboard_append.assert_not_called()
        c.copy.invoke()
        self.root.clipboard_append.assert_called_once_with(c.answer)
        c.new.invoke()
        self.assertEqual(c.action, "clear")
        self.client.send.assert_called_with("clear")
        self.feed(dict(status="cleared"))
        self.assertFalse(c.has_turn)
        self.assertEqual(c.answer, "")
        c.log.delete.assert_called_with("1.0", "end")

    def test_multiline_and_utf8_budget(self):
        self.ready()
        c = self.chat
        self.assertEqual(c.newline(None), "break")
        c.editor.insert.assert_called_once_with("insert", "\n")
        for message in (" ", "文" * 1025):
            c.editor.get.return_value = message
            c.primary.invoke()
            self.assertIsNone(c.action)
            c.editor.delete.assert_not_called()
        c.editor.get.return_value = "文" * 1024
        c.primary.invoke()
        self.assertEqual(c.action, "ask")
        self.client.send.assert_called_with("ask", "文" * 1024)

    def test_cancel_and_discard_late_chunks(self):
        self.ready()
        self.ask()
        self.feed(dict(status="delta", text="前半"))
        c = self.chat
        c.escape(None)
        self.assertEqual(c.action, "cancel")
        self.client.send.assert_called_with("cancel")
        self.feed(dict(status="delta", text="後半"), dict(status="cancelled"),
                  dict(status="delta", text="古いデータ"))
        self.assertEqual(c.answer, "前半")
        self.assertIsNone(c.action)
        self.ask()
        c.close()
        self.client.send.assert_called_with("close")
        self.client.close.assert_called_once()
        self.root.after_cancel.assert_called_once()
        self.root.destroy.assert_called_once()

    def test_missing_during_ask_and_retry_does_not_erase_prior_turns(self):
        self.ready()
        self.ask()
        self.feed(dict(status="missing"))
        self.assertTrue(self.chat.missing)
        self.assertIsNone(self.chat.timer)
        self.chat.log.delete.reset_mock()
        self.chat.primary.invoke()
        self.ready()
        self.chat.log.delete.assert_not_called()
        self.assertTrue(self.chat.has_turn)

    def test_no_stream_timeout_during_steady_progress(self):
        self.ready()
        self.ask()
        self.now.return_value += 130
        self.feed(dict(status="delta", text="結果"))
        self.now.return_value += 130
        self.feed()
        self.assertEqual(self.chat.action, "ask")
        self.now.return_value += 25
        self.feed()
        self.assertIsNone(self.chat.action)
        self.assertFalse(self.chat.connected)
        self.client.send.assert_called_with("cancel")
        self.chat.primary.invoke()
        self.feed(dict(status="cancelled"))
        self.assertEqual(self.chat.action, "status")
        self.now.return_value += 16
        self.feed()
        self.assertIsNone(self.chat.timer)

    def test_error_and_broken_pipe_keep_draft(self):
        self.ready()
        self.ask()
        self.feed(dict(status="error", message="回答がありません。"))
        c = self.chat
        self.assertIsNone(c.action)
        c.editor.delete.reset_mock()
        self.client.send.return_value = False
        c.submit()
        c.editor.delete.assert_not_called()
        self.assertFalse(c.connected)
        self.assertIsNone(c.timer)

    def test_controls_stay_visible_when_folded(self):
        c = self.chat
        self.ready()
        for width, height in ((580,680), (320,520), (300,164), (650,320), (1050,1790), (1120,1240)):
            with self.subTest(width=width, height=height):
                self.root.winfo_screenwidth.return_value = width
                self.root.winfo_screenheight.return_value = height
                c.resize(width, height)
                for widget in (c.new, c.editor, c.copy, c.notice, c.primary, c.log):
                    bounds = widget.place.call_args.kwargs
                    self.assertGreater(bounds["height"], 0)
                    self.assertGreater(bounds["width"], 0)
                    self.assertLessEqual(bounds["x"] + bounds["width"], width + 1)
                    self.assertLessEqual(bounds["y"] + bounds["height"], height + 1)
