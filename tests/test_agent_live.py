"""Exercise opt-in and privacy boundaries without launching an AI client."""
from pathlib import Path
import io
import os
import signal
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))
import agent_live as live


class LiveTests(unittest.TestCase):
    def setUp(self):
        self.popen = self.enterContext(patch("agent_live.subprocess.Popen"))
        self.tty = self.enterContext(patch("agent_live.sys.stdin.isatty", return_value=True))
        self.out = self.enterContext(patch("agent_live.sys.stdout", new=io.StringIO()))
        self.enterContext(patch.object(self.out, "isatty", return_value=True))
        self.answer = self.enterContext(patch("builtins.input", return_value="y"))

    def test_requires_positive_interactive_consent(self):
        for args in (["unknown"], ["claude", "codex"]):
            self.assertEqual(live.main(args), 2)
        self.tty.return_value = False
        self.assertEqual(live.main([]), 2)
        self.answer.assert_not_called()
        self.tty.return_value = True
        for value in ("", "yes", "n"):
            self.answer.return_value = value
            self.assertEqual(live.main(["codex"]), 2)
        self.popen.assert_not_called()

    def test_match_only_by_reading_fresh_files(self):
        roots = []
        def launch(argv, *, cwd, env, **kw):
            root = Path(cwd)
            roots.append(root)
            self.assertEqual(root.parent, Path("/tmp"))
            self.assertEqual(list(root.iterdir()), [root / "probe.txt"])
            self.assertNotIn("OPENAI_API_KEY", env)
            self.assertNotIn("ANTHROPIC_API_KEY", env)
            self.assertEqual(kw["stdin"], subprocess.DEVNULL)
            value = (root / "probe.txt").read_bytes()
            self.assertNotIn(value.decode(), str(argv))
            if argv[0] == "codex":
                self.assertIn("--ignore-user-config", argv)
                self.assertIn("features.shell_tool=false", argv)
                self.assertIn("project_read", argv[-1])
                self.assertTrue(any(v.startswith("mcp_servers.aurora_project.args=") and str(root) in v
                                    for v in argv))
                self.assertEqual(argv[argv.index("--sandbox")+1], "read-only")
                (root / "answer.txt").write_bytes(value + b"\n")
                value = b"private output"
            else:
                self.assertIn("--restricted", argv)
                self.assertEqual(argv[argv.index("--tools")+1], "Read")
            proc = Mock(returncode=0)
            proc.communicate.return_value = (value, b"private stderr")
            return proc
        self.popen.side_effect = launch
        with patch.dict(os.environ, OPENAI_API_KEY="private key", ANTHROPIC_API_KEY="private key"):
            self.assertEqual(live.main([]), 0)
        self.assertEqual(len(set(roots)), 2)
        self.assertFalse(any(root.exists() for root in roots))
        self.assertNotIn("private", self.out.getvalue())

    def test_errors_and_bad_replies_never_print_raw_data(self):
        proc = self.popen.return_value
        for code, err in ((1, b"not logged in"), (182, b"bwrap failed"), (0, b"")):
            proc.returncode = code
            proc.communicate.return_value = (b"private reply", b"private " + err)
            self.assertEqual(live.main(["claude"]), 1)
        self.assertIn("認証", self.out.getvalue())
        self.assertIn("サンドボックス", self.out.getvalue())
        self.assertNotIn("private", self.out.getvalue())

    def test_response_without_file_read_is_not_success(self):
        proc = Mock(returncode=0)
        proc.communicate.return_value = (b"500\n", b"")
        self.popen.side_effect = [PermissionError(), proc]
        with patch("agent_live.secrets.randbelow", side_effect=[100, 200]):
            self.assertEqual(live.main(["claude"]), 1)
        self.assertEqual(self.popen.call_args.kwargs["process_group"], 0)
        self.assertIn("200 and 300", self.popen.call_args.args[0][-1])
        self.assertIn("claude NG", self.out.getvalue())
        self.assertIn("モデルの応答は確認", self.out.getvalue())
        self.assertNotIn("500", self.out.getvalue())

    def test_timeout_reaps_child_and_removes_private_directory(self):
        proc = self.popen.return_value
        proc.pid = 42
        proc.communicate.side_effect = subprocess.TimeoutExpired("private", live.LIMIT)
        with patch("agent_live.os.killpg") as kill:
            self.assertEqual(live.main(["codex"]), 1)
            kill.assert_called_once_with(42, signal.SIGKILL)
        proc.wait.assert_called_once()
        self.assertFalse(Path(self.popen.call_args.kwargs["cwd"]).exists())
        self.assertIn("時間切れ", self.out.getvalue())
        self.assertNotIn("private", self.out.getvalue())
