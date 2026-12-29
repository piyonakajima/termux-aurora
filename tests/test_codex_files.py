"""Exercise the real stdio transport in a temporary project without an account."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))
import codex_files as files


class FileModeTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, HOME=str(self.home)))
        self.project = self.home / "Projects" / '作業 "日本語"'
        self.project.mkdir(parents=True)
        self.text = self.project / "note.txt"
        self.text.write_text("original")
        self.drafts = self.home / "drafts"
        self.drafts.mkdir()

    def rpc(self, drafts):
        import tomllib
        args = files.config(self.project, drafts)
        cfg = tomllib.loads("\n".join(args[1::2]))
        self.assertFalse(cfg["features"]["shell_tool"])
        server = cfg["mcp_servers"][files.SERVER]
        calls = [
            ("initialize", {"protocolVersion": "2025-06-18"}),
            ("tools/list", {}),
            ("tools/call", dict(name="project_read", arguments={"path": "note.txt"})),
            ("tools/call", dict(name="project_read", arguments={"path": "../outside"})),
            ("tools/call", dict(name="project_propose", arguments={"path": "note.txt", "text": "draft"})),
            ("tools/call", dict(name="shell", arguments={"command": "false"})),
        ]
        stdin = "".join(json.dumps(dict(jsonrpc="2.0", id=i, method=name, params=params)) + "\n"
                        for i, (name, params) in enumerate(calls))
        proc = subprocess.run([server["command"], *server["args"]], input=stdin,
                              text=True, capture_output=True, cwd=self.home, timeout=5, check=True)
        self.assertEqual(proc.stderr, "")
        return [json.loads(line)["result"] for line in proc.stdout.splitlines()]

    def test_read_only_transport(self):
        init, listing, read, outside, write, shell = self.rpc(None)
        self.assertIn("tools", init["capabilities"])
        self.assertEqual({t["name"] for t in listing["tools"]}, {"project_read", "project_list"})
        self.assertEqual(read["content"][0]["text"], "original")
        for response in (outside, write, shell):
            self.assertTrue(response["isError"])
        self.assertEqual(self.text.read_text(), "original")

    def test_staging_transport_cannot_apply(self):
        _, listing, _, _, write, shell = self.rpc(self.drafts)
        self.assertIn("project_propose", {t["name"] for t in listing["tools"]})
        self.assertFalse(write.get("isError"))
        self.assertTrue(shell["isError"])
        self.assertEqual(self.text.read_text(), "original")
        self.assertEqual(len(list(self.drafts.glob("*.json"))), 1)

    def test_competing_edit_is_visible_and_requires_explicit_copy(self):
        def competing_edit(*args, cwd, **kwargs):
            files.Project(self.project, cwd.parent / "drafts").propose("note.txt", "proposed")
            self.text.write_text("from another editor")
            return subprocess.CompletedProcess([], 0)

        for answer in ("", "y", "copy"):
            self.text.write_text("original")
            with self.subTest(answer=answer), patch("codex_files.Path.cwd", return_value=self.project), \
                    patch("sys.stdin.isatty", return_value=True), patch("sys.stdout", new=io.StringIO()) as out, \
                    patch.object(out, "isatty", return_value=True), \
                    patch("builtins.input", side_effect=["y", "y", answer]), \
                    patch("codex_files.subprocess.run", side_effect=competing_edit):
                self.assertEqual(files.launch(), 1)
                self.assertEqual(self.text.read_text(), "from another editor")
                copies = list(self.project.glob("aurora-draft-*.txt"))
                if answer == "copy":
                    self.assertEqual(len(copies), 1)
                    self.assertEqual(copies[0].read_text(), "proposed")
                    self.assertEqual(copies[0].stat().st_mode & 0o777, 0o600)
                    self.assertIn(copies[0].name, out.getvalue())
                else:
                    self.assertEqual(copies, [])

    def test_root_and_approval(self):
        with patch("codex_files.Path.cwd", return_value=self.home):
            self.assertEqual(files.project_root(), self.home / "Projects/AuroraFiles")
        for rejected in [self.home.parent, self.home/"Projects/.keys", self.home/"private"]:
            with patch("codex_files.Path.cwd", return_value=rejected), self.assertRaises(ValueError):
                files.project_root()
        with patch("codex_files.Path.cwd", return_value=self.project), \
                patch("sys.stdin.isatty", return_value=True), patch("sys.stdout", new=io.StringIO()) as out, \
                patch.object(out, "isatty", return_value=True), patch("builtins.input", side_effect=["", "y"]), \
                patch("codex_files.subprocess.run") as run, patch("codex_files.Project.review") as review:
            self.assertEqual(files.launch(), 0)
            run.assert_not_called()
            run.return_value.returncode = 1
            self.assertEqual(files.launch(), 1)
            argv = run.call_args.args[0]
            self.assertEqual(argv[:4], ["codex", "--no-daemon", "--sandbox", "read-only"])
            self.assertIn("features.shell_tool=false", argv)
            self.assertNotEqual(run.call_args.kwargs["cwd"], self.project)
            review.assert_not_called()
