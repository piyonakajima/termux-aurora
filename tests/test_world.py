"""Offline game save, deterministic turns and the single local-AI controller."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "desktop"))
from world_state import (Store, advance, choices, fresh_game, fresh_memory,
                         validate_game, validate_memory, resident_prompt, dungeon_prompt)
from world import AI, World


class StateTests(unittest.TestCase):
    def test_play_complete_two_floors_reopen(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            game = fresh_game(10)
            store = Store(folder, "dungeon.json", validate_game, fresh_game)
            for floor in range(1, 3):
                for choice in (0, 1, 1):
                    self.assertEqual(len(choices(game)), 2)
                    self.assertEqual(advance(game, choice), advance(game, choice))
                    game = advance(game, choice)
                    self.assertTrue(store.save(game))
                    self.assertEqual(store.load(), game)
                self.assertEqual(game["floor"], floor)
                self.assertEqual(game["step"], 3)
                self.assertEqual(game["relics"], floor)
                self.assertTrue(game["last_relic"])
                game = advance(game, 1)
                self.assertEqual(game["hp"], 10)
                game = advance(game, 0)
                self.assertTrue(store.save(game))
            self.assertEqual(store.load()["floor"], 3)
            memory = fresh_memory()
            memory["memory"] = game["last_event"]
            resident = Store(folder, "resident.json", validate_memory, fresh_memory)
            self.assertTrue(resident.save(memory))
            self.assertEqual(Store(folder, "resident.json", validate_memory, fresh_memory).load(), memory)
            self.assertIn(memory["memory"], resident_prompt(memory, "こんにちは"))
            self.assertIn(game["last_event"], dungeon_prompt(game))
            self.assertEqual(store.load(), game)
            self.assertEqual(os.stat(store.path).st_mode & 0o777, 0o600)

    def test_bad_save_is_preserved_and_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "dungeon.json").write_text('{"version":99}')
            store = Store(folder, "dungeon.json", validate_game, fresh_game)
            game = store.load()
            self.assertTrue(store.error)
            self.assertFalse(store.save(advance(game, 0)))
            self.assertEqual(store.path.read_text(), '{"version":99}')
            mem = Store(folder, "resident.json", validate_memory, fresh_memory)
            self.assertTrue(mem.save(fresh_memory()))
            self.assertTrue(mem.path.is_file())

    def test_atomic_save_failure_and_invalid_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp), "dungeon.json", validate_game, fresh_game)
            game = fresh_game(1)
            self.assertTrue(store.save(game))
            with patch("world_state.os.replace", side_effect=OSError):
                self.assertFalse(store.save(advance(game, 0)))
            self.assertEqual(store.load(), game)
            self.assertEqual(list(Path(tmp).iterdir()), [store.path])
            with self.assertRaises(ValueError):
                advance(game, "delete everything")
            with self.assertRaises(ValueError):
                validate_game(dict(game, hp=True))

    def test_game_never_executes_model_text(self):
        game = fresh_game(1)
        with self.assertRaises(ValueError):
            advance(game, "$(touch /tmp/never)")
        self.assertEqual(game, fresh_game(1))


class AIControllerTests(unittest.TestCase):
    def setUp(self):
        self.client = Mock(busy=False)
        self.client.send.return_value = True
        self.client.poll.return_value = []
        self.clock = Mock(return_value=0)
        self.ai = AI("private", factory=lambda _: self.client, now=self.clock)

    def feed(self, *events):
        self.client.poll.return_value = events
        return self.ai.poll()

    def ready(self):
        self.ai.connect()
        self.assertEqual(self.client.send.call_args.args, ("status",))
        self.feed(dict(status="ready"))
        self.assertTrue(self.ai.ready)

    def test_single_pending_route_and_text(self):
        self.ready()
        self.assertTrue(self.ai.request("dungeon", 10, "local prompt"))
        self.assertFalse(self.ai.request("resident", 1, "no parallel call"))
        self.assertEqual(self.client.send.call_args.args, ("world", "local prompt"))
        self.assertEqual(self.feed(dict(status="delta", text="第一 "),
                                   dict(status="delta", text="第二"),
                                   dict(status="done")), ("dungeon", 10, "第一 第二"))
        self.assertTrue(self.ai.request("resident", 1, "another"))
        self.assertEqual(self.feed(dict(status="delta", text="思い出"), dict(status="done")),
                         ("resident", 1, "思い出"))

    def test_timeout_reconnect_and_busy(self):
        self.ready()
        self.ai.request("dungeon", 3, "prompt")
        self.clock.return_value = 151
        self.feed()
        self.assertIsNone(self.ai.pending)
        self.assertFalse(self.ai.ready)
        self.client.close.assert_called()
        self.client.busy = True
        self.ai.connect()
        self.assertIn("別の", self.ai.status)
        self.assertIsNone(self.ai.client)

    def test_missing_and_cancel(self):
        self.ai.connect()
        self.feed(dict(status="missing"))
        self.assertFalse(self.ai.ready)
        self.assertIn("aurora llm setup", self.ai.status)
        self.ready()
        self.ai.request("resident", 1, "prompt")
        self.ai.cancel()
        self.assertIsNone(self.ai.pending)
        self.assertIsNone(self.ai.client)

    def test_stale_reply_not_applied(self):
        w = World.__new__(World)
        w.ai = Mock(pending=None)
        w.root = Mock()
        w.refresh_status = Mock()
        w.set_text = Mock()
        w.game = fresh_game(4)
        w.game["turns"] = 4
        w.view = "resident"
        w.resident_reply = "new response"
        w.resident_revision = 3
        w.narration = "new story"
        w.ai.poll.return_value = ("dungeon", 2, "old story")
        w.poll()
        self.assertEqual(w.narration, "new story")
        w.ai.poll.return_value = ("resident", 2, "old reply")
        w.poll()
        self.assertEqual(w.resident_reply, "new response")
        w.set_text.assert_not_called()
        w.ai.poll.return_value = ("dungeon", 4, "invisible story")
        w.poll()
        self.assertEqual(w.narration, "invisible story")
        w.set_text.assert_not_called()
