"""Offline Qwen sessions and real named pipes, with no model or display."""
import io
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "compat"), str(ROOT / "desktop")]
import aurora_llm as host
from qwen_client import QwenClient


class Offline(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, HOME=str(self.home)))
        self.enterContext(patch.object(host.model, "MODEL", self.home / "model.gguf"))
        self.ready = self.enterContext(patch.object(host.model, "ready", return_value=True))
        self.install = self.enterContext(patch.object(host.model, "install"))
        self.which = self.enterContext(patch.object(host.shutil, "which", return_value="llama-server"))
        self.engine = self.enterContext(patch.object(host, "Engine"))
        self.generate = self.engine.return_value.generate
        self.generate.side_effect = self.answer
        self.started = threading.Event()

    def answer(self, messages, emit, cancelled, limit):
        emit(dict(status="loading", message="読込中"))
        emit(dict(status="delta", text="回答"))
        if messages[-1]["content"] == "待機":
            self.started.set()
            if not cancelled.wait(3):
                raise RuntimeError("cancel was never delivered")
            emit(dict(status="delta", text="遅延分"))
            raise host.InferenceError("中止")
        emit(dict(status="delta", text="です。"))
        return dict(tokens=4, tps=2.5, elapsed=1.6, truncated=False)

    def last_turns(self):
        return [(m["role"], m["content"]) for m in self.generate.call_args.args[0]]


class SessionTests(Offline):
    def session(self):
        session = host.Session()
        self.addCleanup(session.clear)
        return session

    def ask(self, session, text):
        return session.reply(text, lambda event: None, threading.Event())

    def test_missing_never_installs_or_launches(self):
        session = self.session()
        for binary, ready in ((None, True), ("llama-server", False)):
            self.which.return_value = binary
            self.ready.return_value = ready
            result = self.ask(session, "質問")
            self.assertEqual(result["status"], "missing")
            self.assertIn("aurora llm setup", result["message"])
        self.install.assert_not_called()
        self.engine.assert_not_called()

    def test_history_retains_complete_recent_pairs_and_fits_utf8_budget(self):
        session = self.session()
        for i in range(10):
            self.assertEqual(self.ask(session, str(i))["status"], "done")
        self.engine.assert_called_once()
        self.assertEqual(session.history, [(str(i), "回答です。") for i in range(2, 10)])
        self.assertEqual(self.last_turns()[1:3], [("user", "1"), ("assistant", "回答です。")])
        self.assertEqual(self.last_turns()[-1], ("user", "9"))
        full = "字" * 1024
        self.assertEqual(self.ask(session, full)["status"], "done")
        self.assertEqual(self.last_turns(), [("system", host.PROMPT), ("user", full)])
        self.assertEqual(self.ask(session, "続き")["status"], "done")
        self.assertEqual(self.last_turns(), [("system", host.PROMPT), ("user", "続き")])
        for bad in (" ", "a\0b", full + "x"):
            self.assertEqual(self.ask(session, bad)["status"], "error")
        self.assertEqual(session.history[-1][0], "続き")
        self.assertEqual(self.generate.call_count, 12)

    def test_world_turn_is_stateless_and_shares_loaded_engine(self):
        session = self.session()
        self.ask(session, "private chat")
        for prompt in ("dungeon", "resident"):
            result = session.reply(prompt, lambda _: None, threading.Event(), action="world")
            self.assertEqual(result["status"], "done")
            self.assertEqual(self.last_turns(), [("system", host.PROMPT), ("user", prompt)])
            self.assertEqual(self.generate.call_args.kwargs["limit"], 160)
        self.assertEqual(session.history, [("private chat", "回答です。")])
        self.engine.assert_called_once()

    def test_one_model_lock_and_failed_turns(self):
        first, second = self.session(), self.session()
        self.assertEqual(self.ask(first, "最初")["status"], "done")
        self.assertEqual(self.ask(second, "競合")["status"], "error")
        self.engine.assert_called_once()
        first.release()
        self.assertEqual(self.ask(second, "再試行")["status"], "done")
        second.clear()
        self.assertEqual(second.history, [])
        self.generate.side_effect = OSError("PRIVATE")
        failed = self.ask(first, "失敗")
        self.assertEqual(failed["status"], "error")
        self.assertNotIn("PRIVATE", str(failed))
        self.generate.side_effect = None
        self.generate.return_value = {}
        self.assertEqual(self.ask(first, "空の回答")["status"], "error")
        self.assertEqual(first.history, [("最初", "回答です。")])
        self.assertIsNone(first.lock)

    def cli(self, *args, stdin=""):
        output, errors = io.StringIO(), io.StringIO()
        with patch.multiple(sys, stdout=output, stderr=errors, stdin=io.StringIO(stdin)):
            code = host.main(list(args))
        return code, output.getvalue(), errors.getvalue()

    def test_setup_smoke_and_experimental_benchmark(self):
        code, out, _ = self.cli("setup")
        self.assertEqual(code, 0)
        self.install.assert_called_once()
        self.assertIn("回答です。", out)
        self.assertEqual(self.last_turns()[-1], ("user", host.DEMO))
        self.assertEqual(self.generate.call_args.kwargs["limit"], 48)
        code, out, errors = self.cli("bench", "--gpu")
        self.assertEqual(code, 0)
        self.engine.assert_called_with(host.model.MODEL, gpu=True)
        self.assertEqual(self.last_turns()[-1], ("user", host.BENCH))
        self.assertEqual(self.generate.call_args.kwargs["limit"], 128)
        self.assertIn("2.5", errors)
        self.assertEqual(self.cli("setup", "--gpu")[0], 2)
        self.install.assert_called_once()

    def test_status_verifies_model_and_chat_resets(self):
        with patch.object(host.model, "verify", side_effect=[False, True]):
            self.assertEqual(self.cli("status")[0], 1)
            self.assertEqual(self.cli("status")[0], 0)
        self.engine.assert_not_called()
        code, out, _ = self.cli("chat", stdin="前\n/clear\n後\n/exit\n無視\n")
        self.assertEqual(code, 0)
        self.assertEqual(out.count("回答です。"), 2)
        self.assertEqual(self.last_turns(), [("system", host.PROMPT), ("user", "後")])
        self.assertEqual(self.engine.return_value.close.call_count, 2)
        self.assertEqual(host.plain("A\x1b\x07\nB"), "A\nB")
        self.install.assert_not_called()


class PipeTests(Offline):
    def setUp(self):
        super().setUp()
        self.input = self.home / "qwen-in"
        self.output = self.home / "qwen-out"
        for fifo in (self.input, self.output):
            os.mkfifo(fifo, 0o600)
        self.reader = os.open(self.input, os.O_RDONLY | os.O_NONBLOCK)
        self.addCleanup(os.close, self.reader)
        self.client = self.connect()
        self.bridge = host.Bridge(self.output)
        self.addCleanup(self.bridge.disconnect)

    def connect(self):
        os.environ["AURORA_QWEN"] = str(self.home)
        client = QwenClient()
        self.addCleanup(client.close)
        return client

    def command(self, action, text=""):
        self.assertTrue(self.client.send(action, text))
        frame = os.read(self.reader, 4096)
        self.assertEqual(frame.count(b"\n"), 1)
        self.bridge.command(frame.rstrip(b"\n"))

    def finish(self):
        self.bridge.thread.join(timeout=3)
        self.assertFalse(self.bridge.thread.is_alive())

    def statuses(self):
        return [event["status"] for event in self.client.poll()]

    def test_round_trip_clear_and_close(self):
        self.command("status")
        self.assertEqual(self.statuses(), ["ready"])
        text = " $(false)\n改行\n/clear "
        self.command("ask", text)
        self.finish()
        self.assertEqual(self.statuses(), ["loading", "delta", "delta", "done"])
        self.assertEqual(self.bridge.session.history, [(text, "回答です。")])
        self.command("clear")
        self.assertEqual(self.statuses(), ["cleared"])
        self.assertEqual(self.bridge.session.history, [])
        self.command("ask", "字" * 1024)
        self.finish()
        self.assertEqual(len(self.last_turns()), 2)
        self.command("close")
        self.assertIsNone(self.bridge.sid)
        self.assertEqual(self.bridge.session.history, [])
        self.assertIsNone(self.bridge.session.lock)

    def test_busy_cancel_discards_partial_text_then_retries(self):
        self.command("status")
        self.command("ask", "待機")
        self.assertTrue(self.started.wait(1))
        self.assertEqual(self.statuses(), ["ready", "loading", "delta"])
        self.command("ask", "重複")
        self.assertEqual(self.statuses(), ["error"])
        self.command("cancel")
        self.finish()
        self.assertEqual(self.statuses(), ["cancelled"])
        self.assertEqual(self.bridge.session.history, [])
        self.assertIsNone(self.bridge.session.lock)
        self.command("ask", "再送")
        self.finish()
        self.assertEqual(self.last_turns(), [("system", host.PROMPT), ("user", "再送")])

    def test_reopen_during_generation_filters_old_session(self):
        self.command("status")
        self.command("ask", "待機")
        self.assertTrue(self.started.wait(1))
        self.assertTrue(self.connect().busy)
        old = self.client.session
        self.client.close()
        self.client = self.connect()
        self.command("status")
        self.assertEqual(self.statuses(), ["ready"])
        self.bridge.command(f"{old} ask stale".encode())
        self.assertIsNone(self.bridge.thread)
        self.assertEqual(self.bridge.session.history, [])

    def test_rejects_bad_commands_and_foreign_replies(self):
        self.command("status")
        self.assertFalse(self.client.send("ask", "字" * 1025))
        self.assertFalse(self.client.send("ask", "\0"))
        self.assertFalse(self.client.send("clear", "text"))
        self.assertFalse(self.client.send("setup"))
        sid = self.client.session.encode()
        for frame in (b"\xff", b"ask prompt", sid + b" setup ", sid + b" close text",
                      sid + b" ask " + b"x" * 4096):
            self.bridge.command(frame)
        self.engine.assert_not_called()
        self.install.assert_not_called()
        host.write_event(self.output, "other", dict(status="done"))
        host.write_event(self.output, self.client.session, dict(status="unknown"))
        self.assertEqual(self.statuses(), ["ready"])

    def test_world_client_two_views_share_bridge(self):
        from world import WorldClient
        self.client.close()
        self.client = WorldClient(str(self.home))
        self.addCleanup(self.client.close)
        self.command("status")
        self.assertEqual(self.statuses(), ["ready"])
        for prompt in ("dungeon", "resident"):
            self.command("world", prompt)
            self.finish()
            self.assertEqual(self.statuses(), ["loading", "delta", "delta", "done"])
            self.assertEqual(self.last_turns(), [("system", host.PROMPT), ("user", prompt)])
            self.assertEqual(self.bridge.session.history, [])
        self.engine.assert_called_once()
        self.assertTrue(self.connect().busy)
        self.command("close")
        self.assertIsNone(self.bridge.session.lock)

    def test_paths_must_be_pipes(self):
        self.client.close()
        self.output.unlink()
        self.output.write_text("untouched")
        self.assertFalse(self.connect().send("status"))
        with self.assertRaises(ValueError):
            host.write_event(self.output, "unused", dict(status="ready"))
        self.assertEqual(self.output.read_text(), "untouched")
        self.output.unlink()
        self.output.symlink_to(self.input)
        self.assertFalse(self.connect().send("status"))
        with self.assertRaises(OSError):
            host.write_event(self.output, "unused", dict(status="ready"))
