"""Telegram Bot API protocol tests. All sockets replaced, including on setup."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))
import auto
import auto_telegram as telegram


TOKEN = "123456:" + "S" * 30
OWNER = 5123456789
NAME = "example"
CHAT = {"type": "private", "id": OWNER}


def message(i, text="/add private task", **extra):
    body = {"chat": CHAT, "from": {"id": OWNER, "is_bot": False}, "text": text}
    return {"update_id": i, "message": dict(body, **extra)}


class BotTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, HOME=str(self.home)))
        self.folder = self.home / "Projects" / NAME
        self.folder.mkdir(parents=True)
        self.q = auto.Queue()
        self.addCleanup(self.q.db.close)
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        self.enterContext(patch("sys.stdin.isatty", return_value=True))
        self.enterContext(patch("sys.stdout.isatty", return_value=True))
        self.enterContext(patch("getpass.getpass", return_value=TOKEN))
        https = self.enterContext(patch("http.client.HTTPSConnection"))
        self.client = https.return_value
        self.response = self.client.getresponse.return_value
        self.response.status = 200
        self.updates = [message(80)]
        self.sent = []
        self.failed = None

        def api(verb, path, body, headers):
            self.assertEqual(verb, "POST")
            self.assertTrue(path.startswith("/bot" + TOKEN + "/"))
            method, data = path.split("/")[-1], json.loads(body)
            if method == self.failed:
                raise OSError(TOKEN)
            if method == "getChat":
                answer = CHAT
            elif method == "getUpdates":
                answer = self.updates
            else:
                self.assertEqual(method, "sendMessage")
                self.assertEqual(data["chat_id"], OWNER)
                self.sent.append(data["text"])
                answer = {}
            self.response.read.return_value = json.dumps({"ok": True, "result": answer}).encode()

        self.client.request.side_effect = api

    def configure(self):
        with patch("builtins.input", side_effect=[str(OWNER), "y"]):
            telegram.configure(self.q, lambda: NAME, auto.folder)
        body = json.loads(self.client.request.call_args.args[2])
        self.assertEqual(body["offset"], -1)
        self.assertEqual(telegram._file(self.q).stat().st_mode & 0o777, 0o600)

    def jobs(self):
        return list(self.q.db.execute("SELECT * FROM jobs"))

    def test_disabled_until_consent_and_disable_removes_token(self):
        with patch("builtins.input", side_effect=[str(OWNER), ""]):
            telegram.configure(self.q, lambda: NAME, auto.folder)
        self.assertTrue(telegram.poll(self.q))
        self.client.request.assert_not_called()
        self.configure()
        telegram.disable(self.q)
        self.assertFalse(telegram.enabled(self.q))
        self.client.request.reset_mock()
        telegram.poll(self.q)
        telegram.notify(self.q, 1, "ready")
        self.client.request.assert_not_called()
        self.assertNotIn(TOKEN, self.out.getvalue())
        self.assertNotIn(TOKEN.encode(), (self.q.base / "queue.sqlite3").read_bytes())

    def test_owner_only_no_backlog_edit_forward_or_remote_review(self):
        self.configure()
        self.updates += [
            message(81, chat={"id": OWNER, "type": "group"}),
            message(82, **{"from": {"is_bot": False, "id": OWNER + 1}}),
            message(83, chat={"id": OWNER + 1, "type": "private"}),
            message(84, forward_origin={}), message(85, edit_date=4),
            {"update_id": 86, "edited_message": message(86)["message"]},
            message(87, "/review 1"), message(88, "/add 応答の確認"),
        ]
        self.assertTrue(telegram.poll(self.q))
        [job] = self.jobs()
        self.assertEqual((job["name"], job["prompt"]), (NAME, "応答の確認"))
        self.assertEqual(self.sent, ["待機 1  確認待ち 0  保留 0"])
        self.updates = [message(89, "/stop"), message(90)]
        self.assertTrue(telegram.poll(self.q))
        self.assertTrue(self.q.stopped())
        self.assertEqual(len(self.jobs()), 1)

    def test_idempotent_after_restart_even_if_acknowledgement_failed(self):
        self.configure()
        self.updates = [message(81)]
        self.failed = "sendMessage"
        self.assertFalse(telegram.poll(self.q))
        other = auto.Queue()
        self.addCleanup(other.db.close)
        self.assertTrue(telegram.poll(other))
        self.assertEqual(len(self.jobs()), 1)
        self.assertEqual(json.loads(self.client.request.call_args.args[2])["offset"], 82)
        self.failed = "getUpdates"
        self.assertFalse(telegram.poll(self.q))
        self.assertNotIn(TOKEN, self.out.getvalue())

    def test_replaced_project_never_receives_queued_tasks(self):
        self.configure()
        self.folder.rename(self.folder.with_name("old"))
        self.folder.mkdir()
        self.updates = [message(81)]
        self.assertTrue(telegram.poll(self.q))
        self.assertEqual(self.jobs(), [])

    def test_only_selected_project_counts_and_state_may_be_sent(self):
        self.configure()
        self.q.add(NAME, "private")
        self.q.add("AuroraFiles", "sensitive")
        with self.q.db:
            self.q.db.execute("UPDATE jobs SET state='ready',result='secret'")
        telegram.notify(self.q, 1, "ready")
        telegram.notify(self.q, 2, "ready")
        self.updates = [message(81, "/status")]
        self.assertTrue(telegram.poll(self.q))
        self.assertEqual(self.sent, ["#1 確認待ち", "待機 0  確認待ち 1  保留 0"])

    def test_setup_network_failure_and_redirect_are_sanitized(self):
        for fail, status in ((None, 302), ("getChat", 200)):
            self.failed = fail
            self.response.status = status
            with self.assertRaises(telegram.TelegramError) as caught:
                self.configure()
            self.assertNotIn(TOKEN, str(caught.exception))
            self.assertFalse(telegram.enabled(self.q))


if __name__ == "__main__":
    unittest.main()
