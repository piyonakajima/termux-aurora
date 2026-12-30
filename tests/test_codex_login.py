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
from codex_login import Login, phone_login, valid_url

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

    def test_phone_browser_receives_only_a_valid_request_on_a_pipe(self):
        for status, url, completed, wanted, result in (
            (0, None, False, "ready\n", 0),
            (2, None, False, "", 2),
            (1, URL.replace("localhost", "example.org").replace("127.0.0.1", "example.org"),
             True, "", 1),
            (1, URL, False, URL + "\n", 1),
            (1, URL, True, URL + "\ncomplete\n", 0),
        ):
            r, w = os.pipe()
            with self.subTest(status=status, completed=completed), os.fdopen(r) as incoming, \
                    patch("codex_login.Login") as start, patch("codex_login.sleep"), \
                    patch("subprocess.run", return_value=Mock(returncode=status)):
                login = start.return_value
                login.url = url
                login.poll.side_effect = [None, None, completed]
                with os.fdopen(w, "w") as out:
                    self.assertEqual(phone_login(out), result)
                self.assertEqual(incoming.read(), wanted)
                if status == 1:
                    login.close.assert_called_once_with()
                else:
                    start.assert_not_called()

    def test_phone_login_stops_when_the_android_reader_closes(self):
        with tempfile.TemporaryFile(mode="w+") as f:
            self.assertEqual(phone_login(f), 2)
            self.assertEqual(f.tell(), 0)
        r, w = os.pipe()
        with os.fdopen(w, "w") as out, patch("codex_login.Login") as start, \
                patch("subprocess.run", return_value=Mock(returncode=1)), \
                patch("codex_login.sleep", side_effect=lambda _: os.close(r)):
            login = start.return_value
            login.url = URL
            login.poll.return_value = None
            self.assertEqual(phone_login(out), 1)
            login.close.assert_called_once_with()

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
            prefs = Path(directory, "user.js").read_text()
            self.assertIn("gfx.e10s.font-list.shared", prefs)
            self.assertIn('user_pref("javascript.options.ion", true);', prefs)
            self.assertIn('user_pref("javascript.options.self_hosted.use_shared_memory", false);', prefs)
            self.assertIn('user_pref("browser.startup.homepage_override.mstone", "ignore");', prefs)
            self.assertIn('user_pref("startup.homepage_welcome_url", "");', prefs)
            self.assertIn('user_pref("startup.homepage_welcome_url.additional", "");', prefs)
            for key in ("sandbox", "fission", "security.", URL):
                self.assertNotIn(key, prefs)
            self.assertNotIn("AURORA_CAST", opts["env"])
            self.assertNotIn("MOZ_DISABLE_CONTENT_SANDBOX", opts["env"])
            self.assertEqual(opts["stderr"], subprocess.DEVNULL)
            self.assertEqual(opts["stdout"], subprocess.DEVNULL)

    def test_login_speed_can_be_disabled_without_restoring_welcome_tabs(self):
        with tempfile.TemporaryDirectory() as directory, patch("subprocess.Popen") as spawn, \
                patch.dict(os.environ, {"AURORA_FIREFOX_SPEED": "0"}, clear=True):
            browser.login_firefox(URL, Path(directory), 144, 1190, 1540)
            prefs = Path(directory, "user.js").read_text()
            self.assertIn('user_pref("javascript.options.ion", false);', prefs)
            self.assertIn('user_pref("browser.startup.homepage_override.mstone", "ignore");', prefs)
            self.assertNotIn("AURORA_FIREFOX_SPEED", spawn.call_args.kwargs["env"])

    def test_login_startup_preferences_stay_out_of_persistent_profiles(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(browser, "CONFIG", Path(directory)):
            for youtube in (False, True):
                profile = browser.compatibility_profile(144, youtube=youtube, recovery=True)
                prefs = (profile / "user.js").read_text()
                self.assertNotIn("homepage_override.mstone", prefs)
                self.assertNotIn("homepage_welcome_url", prefs)
