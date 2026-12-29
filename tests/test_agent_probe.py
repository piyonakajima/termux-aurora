"""PTY checks are local only. Never use the developer's actual account or keys."""
from pathlib import Path
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))
from agent_probe import probe, screen


class TestProbe(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {
            "HOME": str(self.home), "OPENAI_API_KEY": "unavailable", "DISPLAY": ":20",
            "ANTHROPIC_API_KEY": "unavailable", "AURORA_ANDROID": "unavailable",
        }))
        self.bin = self.home / ".local/bin"
        self.bin.mkdir(parents=True)

    def cli(self, name, source):
        path = self.bin / name
        path.write_text("#!/bin/bash\nset -eu\n" + source)
        path.chmod(0o700)

    def test_interactive_uses_private_home_and_answers_cursor_queries(self):
        self.cli("codex", r'''
[[ $# == 1 && $1 == --no-daemon ]]
[[ -t 0 && -t 1 && -t 2 && $PWD == "$HOME/project" && -d $CODEX_HOME ]]
[[ ! -v DISPLAY && ! -v OPENAI_API_KEY && ! -v ANTHROPIC_API_KEY && ! -v AURORA_ANDROID ]]
stty raw -echo
printf '\033[6n'
read -t 2 -rn 6 response
[[ $response == $'\033[1;1R' ]]
printf '\033[1mSign in\033[0m\033[2;3Hwith ChatGPT'
sleep 10
''')
        self.assertEqual(probe("codex", seconds=4), (True, "ログイン選択"))
        self.assertFalse((self.home / ".codex").exists())

    def test_theme(self):
        self.cli("claude", "echo 'Dark mode and Light mode'; sleep 8")
        self.assertEqual(probe("claude", seconds=2), (True, "テーマ選択"))

    def test_codex_sandbox_must_read_file_without_login(self):
        self.cli("codex", """
[[ $* == 'sandbox -- /bin/cat probe.txt' && ! -v OPENAI_API_KEY ]]
[[ ! -e "$HOME/.codex/auth.json" ]]
shift 2
exec "$@"
""")
        self.assertTrue(probe("codex", sandbox=True)[0])
        self.assertFalse(list(self.home.glob(".aurora-check-*")))
        for source in ("echo OK", "echo 'bwrap: private' >&2; exit 1"):
            self.cli("codex", source)
            ok, detail = probe("codex", sandbox=True)
            self.assertFalse(ok)
            self.assertNotIn("private", detail)

    def test_connection_failure(self):
        self.cli("claude", "echo 'Unable to connect to private'; exit 1")
        ok, detail = probe("claude", seconds=2)
        self.assertFalse(ok)
        self.assertIn("接続", detail)
        self.assertNotIn("private", detail)

    def test_banner_crash_and_stall_do_not_pass(self):
        self.assertIsNone(screen("claude", b"Welcome to Claude Code v1.0"))
        self.assertIsNone(screen("codex", b"OpenAI Codex ready"))
        for source in ("echo 'secret'; exit 1", "echo 'secret'; sleep 10",
                       "echo 'secret Sign in with ChatGPT'; exit 5"):
            self.cli("codex", source)
            ok, detail = probe("codex", seconds=.45)
            self.assertFalse(ok)
            self.assertNotIn("secret", detail)


if __name__ == "__main__":
    unittest.main()
