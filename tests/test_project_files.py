"""Restricted project operations require no credentials or network."""
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))
from project_files import MAX_BYTES, Project


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = self.base / "作業 folder"
        self.drafts = self.base / "drafts"
        self.drafts.mkdir(mode=0o700)
        (self.root / "src").mkdir(parents=True)
        self.file = self.root / "src" / "main.py"
        self.file.write_bytes(b"original\r\n")
        self.p = Project(self.root, self.drafts)

    def review(self, answer):
        with patch("sys.stdin.isatty", return_value=True), patch("sys.stdout", new=io.StringIO()) as out, \
                patch.object(out, "isatty", return_value=True), patch("builtins.input", side_effect=answer):
            # The launcher constructs its own instance after the MCP server exits.
            return Project(self.root, self.drafts).review(), out.getvalue()

    def test_allowed_and_excluded(self):
        for name in (".env", "id_rsa", "credentials.json", "server.pem", "a\x1b[0m"):
            (self.root / name).write_text("private")
        os.mkfifo(self.root / "pipe")
        (self.root / "escape").symlink_to(self.base)
        (self.root / "link").symlink_to(self.file)
        (self.root / "secret").write_text("private")
        os.link(self.root / "secret", self.root / "hard")
        self.assertEqual(self.p.list(), "src/")
        self.assertEqual(self.p.list("src"), "main.py")
        self.assertEqual(self.p.read("src/main.py"), "original\r\n")
        for path in ("", "../outside", "/etc/passwd", "./src", "src//main.py", "escape/o",
                     "pipe", "link", "hard", ".env", "id_rsa", "credentials.json", "server.pem",
                     "a\x1b[0m", ".git/hooks/x", "src/../y", "a\u202e.py", "x\ny"):
            with self.subTest(path=path):
                with self.assertRaises(ValueError):
                    self.p.read(path)
                with self.assertRaises(ValueError):
                    self.p.propose(path, "unsafe")
        self.assertFalse(any(self.drafts.iterdir()))

    def test_size_type_and_read_only(self):
        for raw in (b"x" * (MAX_BYTES + 1), b"\0", b"\xff"):
            self.file.write_bytes(raw)
            with self.assertRaises(ValueError):
                self.p.read("src/main.py")
        self.file.write_bytes(b"hello")
        with self.assertRaises(ValueError):
            Project(self.root).propose("src/main.py", "new")
        with self.assertRaises(ValueError):
            self.p.propose("new.py", "x" * (MAX_BYTES + 1))
        self.file.chmod(0o755)
        with self.assertRaises(ValueError):
            self.p.propose("src/main.py", "new")

    def test_review_replaces_only_approved_text(self):
        self.file.chmod(0o640)
        self.p.propose("src/main.py", "superseded")
        self.p.propose("src/main.py", "changed\x1b[0m\n")
        self.assertEqual(self.file.read_bytes(), b"original\r\n")
        with patch("sys.stdin.isatty", return_value=False):
            self.assertEqual(self.p.review(), 0)
        self.assertEqual(self.review([""])[0], 0)
        self.assertEqual(self.file.read_bytes(), b"original\r\n")
        count, output = self.review(["y"])
        self.assertEqual(count, 1)
        self.assertNotIn("\x1b", output)
        self.assertNotIn("superseded", output)
        self.assertEqual(self.file.read_bytes(), b"changed\x1b[0m\n")
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o640)

    def test_creation_and_races(self):
        self.p.propose("new.py", "新規")
        self.assertFalse((self.root / "new.py").exists())
        self.assertEqual(self.review(["y"])[0], 1)
        self.assertEqual((self.root / "new.py").read_text(), "新規")
        self.p.propose("src/main.py", "unsafe")
        self.file.write_text("newer")
        self.assertEqual(self.review(["y"] * 4)[0], 0)
        self.assertEqual(self.file.read_text(), "newer")
        self.file.unlink()
        self.file.symlink_to(self.root / "new.py")
        self.assertEqual(self.review(["y"] * 4)[0], 0)
        self.assertTrue(self.file.is_symlink())
        self.assertEqual(self.file.read_text(), "新規")

    def test_conflict_copy_cannot_overwrite_or_follow_a_swapped_directory(self):
        self.p.propose("src/main.py", "my proposed text")
        self.file.write_text("edited elsewhere")
        other = self.file.with_name("aurora-draft-known.txt")
        other.write_text("unrelated")
        with patch("project_files.secrets.token_hex", return_value="known"):
            count, message = self.review(["y", "copy"])
        self.assertIn("保存できません", message)
        self.assertEqual(count, 0)
        self.assertEqual(other.read_text(), "unrelated")
        self.assertEqual(self.file.read_text(), "edited elsewhere")

        answers = iter(("y", "copy"))

        def answer(_):
            reply = next(answers)
            if reply == "copy":
                self.file.parent.rename(self.root / "old")
                self.file.parent.mkdir()
            return reply

        count, message = self.review(answer)
        self.assertIn("保存できません", message)
        self.assertEqual(count, 0)
        self.assertEqual(list(self.file.parent.iterdir()), [])
