"""Browser login tests without browser traffic or credentials."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))
import browser
from codex_login import Login, valid_url

URL = ("https://auth.openai.com/oauth/authorize?state=example&code_challenge=mock"
       "&redirect_uri=http%3A%2F%2F127.0.0.1%3A1455%2Fauth%2Fcallback")


class LoginTests(unittest.TestCase):
    def session(self):
        reader, writer = os.pipe()
        self.addCleanup(os.close, writer)
        server = Mock(stdin=io.BytesIO(), stdout=os.fdopen(reader, "rb"))
        server.poll.return_value = 0
        with patch("subprocess.Popen", return_value=server) as launch:
            login = Login(dict(CODEX_APP_SERVER_LOGIN_ISSUER="https://example.org"))
        self.addCleanup(login.close)
        self.assertNotIn("CODEX_APP_SERVER_LOGIN_ISSUER", launch.call_args.kwargs["env"])
        self.assertEqual(launch.call_args.kwargs["stderr"], subprocess.DEVNULL)
        self.assertIsNone(login.poll())
        os.write(writer, b'{"id":1,')
        self.assertIsNone(login.poll())
        os.write(writer, b'"result":{}}\n{"method":"account/updated"}\n')
        self.assertIsNone(login.poll())
        messages = [json.loads(line) for line in server.stdin.getvalue().splitlines()]
        self.assertEqual([m["method"] for m in messages],
                         ["initialize", "initialized", "account/login/start"])
        self.assertEqual(messages[-1]["params"], {"type": "chatgpt"})
        self.assertIsNone(login.url)
        return login, writer

    def test_endpoint_and_callback_are_both_checked(self):
        self.assertTrue(valid_url(URL))
        self.assertTrue(valid_url(URL.replace("1455", "1457")))
        for url in (None, URL + "\n", URL + "&redirect_uri=", URL + "#test",
                    URL.replace("https:", "http:"), URL.replace(".com", ".com.fake"),
                    URL.replace(".com", ".com@other.invalid"), URL.replace("1455", "80"),
                    URL.replace("127.0.0.1", "other.invalid"), URL.replace("state=", "x=")):
            self.assertFalse(valid_url(url))

    def test_only_completion_for_our_login_is_accepted(self):
        for ok in (True, False):
            login, writer = self.session()
            def feed(message):
                os.write(writer, json.dumps(message).encode() + b"\n")
                return login.poll()
            self.assertIsNone(feed({"id": 2, "result": {"type": "chatgpt",
                                     "loginId": "ours", "authUrl": URL}}))
            self.assertEqual(login.url, URL)
            event = "account/login/completed"
            self.assertIsNone(feed({"method": event, "params": {"loginId": "other", "success": True}}))
            self.assertIs(feed({"method": event, "params": {"loginId": "ours", "success": ok}}), ok)

    def test_abort_and_protocol_failure_do_not_launch_a_browser(self):
        for failure in (b'{"id":2,"error":{"message":"private"}}\n', b'bad\n',
                        b'{"id":2,"result":{"type":"chatgpt","authUrl":"file:///tmp"}}\n'):
            login, writer = self.session()
            os.write(writer, failure)
            self.assertFalse(login.poll())
            self.assertIsNone(login.url)
        login, writer = self.session()
        login.deadline = 0
        self.assertIs(login.poll(), False)

    def test_private_firefox_keeps_the_sandbox_and_logs_no_url(self):
        with tempfile.TemporaryDirectory() as directory, patch("subprocess.Popen") as spawn, \
                patch.dict(os.environ, {"AURORA_CAST": "test", "MOZ_DISABLE_CONTENT_SANDBOX": "1"},
                           clear=True):
            browser.login_firefox(URL, Path(directory), 144, 1190, 1540)
            args, opts = spawn.call_args.args[0], spawn.call_args.kwargs
            self.assertEqual(args[:3], ["dbus-run-session", "--", "firefox-esr"])
            self.assertIn("--no-remote", args)
            self.assertEqual(args[args.index("--profile")+1], directory)
            self.assertEqual(args[-2:], ["--private-window", URL])
            self.assertIn("gfx.e10s.font-list.shared", Path(directory, "user.js").read_text())
            self.assertNotIn("AURORA_CAST", opts["env"])
            self.assertNotIn("MOZ_DISABLE_CONTENT_SANDBOX", opts["env"])
            self.assertEqual(opts["stderr"], subprocess.DEVNULL)
            self.assertEqual(opts["stdout"], subprocess.DEVNULL)
