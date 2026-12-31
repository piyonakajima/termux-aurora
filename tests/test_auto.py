"""End-to-end queue, process lifecycle, review and recovery without a paid account."""
from contextlib import redirect_stdout
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))
import auto
from project_files import Project
from test_auto_codex import FAKE


class QueueTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, HOME=str(self.home)))
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        self.q = auto.Queue()
        self.addCleanup(self.q.db.close)
        self.root = self.home / "Projects/夜の 作業"
        self.root.mkdir(parents=True)
        self.source = self.root / "test.txt"
        self.source.write_text("before")
        self.cli = self.home / ".local/bin/codex"
        self.cli.parent.mkdir(exist_ok=True)
        self.cli.write_text(FAKE)
        self.cli.chmod(0o700)
        (self.home / "mode").write_text("good")

    def job(self, number=1):
        return self.q.db.execute("SELECT * FROM jobs WHERE id=?", (number,)).fetchone()

    def submit(self):
        self.q.add(self.root.name, "private 変更案を作成")

    def cmd(self, *args):
        return [sys.executable, "-I", auto.__file__, *args]

    def worker(self):
        proc = subprocess.Popen(self.cmd("run"), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        def cleanup():
            if proc.poll() is None:
                proc.kill()
            proc.communicate(timeout=5)
        self.addCleanup(cleanup)
        return proc

    def wait_for(self, condition):
        end = time.monotonic() + 8
        while not condition():
            if time.monotonic() >= end:
                self.fail("worker did not reach expected state")
            time.sleep(.05)

    def test_review_with_approval_and_stale_target(self):
        self.submit()
        self.submit()
        self.q.work("once")
        self.assertEqual(self.job()["state"], "ready")
        self.assertEqual(self.job(2)["state"], "queued")
        self.assertEqual(self.source.read_text(), "before")
        self.assertIn("提案", self.job()["result"])
        self.assertNotIn("private diagnostics", self.job()["result"])
        self.q.work("once")
        with patch("sys.stdin.isatty", return_value=True), patch.object(self.out, "isatty", return_value=True):
            with patch("builtins.input", side_effect=["n"]):
                self.q.change("review", "1")
            self.assertEqual(self.source.read_text(), "before")
            with patch("builtins.input", side_effect=["y", "y", "y"]):
                self.q.change("review", "1")
            self.assertEqual(self.source.read_text(), "after")
            self.assertEqual(self.job()["state"], "reviewed")
            self.source.write_text("changed")
            with patch("builtins.input", side_effect=["y", "y", ""]), self.assertRaises(auto.Notice):
                self.q.change("review", "2")
            self.assertEqual(self.source.read_text(), "changed")

    def test_worker_empty_stop_and_lock(self):
        proc = self.worker()
        self.wait_for(self.q.active)
        self.assertFalse((self.home / "ran").exists())
        with self.assertRaises(auto.Notice):
            self.q.work("once")
        self.q.stop()
        self.assertEqual(proc.wait(timeout=5), 0)
        self.assertFalse(self.q.active())

    def test_stop_mid_turn_and_retry(self):
        self.submit()
        (self.home / "mode").write_text("timeout")
        proc = self.worker()
        self.wait_for((self.home / "ran").exists)
        self.q.stop()
        self.assertNotEqual(proc.wait(timeout=5), 0)
        self.assertEqual(self.job()["state"], "paused")
        self.q.change("retry", "1")
        self.assertEqual(self.job()["state"], "queued")
        (self.home / "mode").write_text("good")
        self.q.work("once")
        self.assertEqual(self.job()["attempt"], 2)
        self.assertEqual(self.job()["state"], "ready")
        self.assertEqual(self.source.read_text(), "before")

    def test_restart_never_replays_interrupted_turn(self):
        self.submit()
        with self.q.db:
            self.q.db.execute("UPDATE jobs SET state='running'")
        self.q.work("once")
        self.assertFalse((self.home / "ran").exists())
        self.assertEqual(self.job()["state"], "paused")
        self.q.change("cancel", "1")
        self.assertEqual(self.job()["state"], "cancelled")
        with self.assertRaises(auto.Notice):
            self.q.change("retry", "1")

    def test_idle_loop_polls_but_never_calls_codex(self):
        with patch.object(auto.auto_codex, "run") as run, patch.object(self.q, "tick", wraps=self.q.tick) as tick, \
                patch.object(auto, "INTERVAL", 0), patch.object(self.q, "stopped", side_effect=[False]*6+[True]):
            self.q.work("run")
            self.assertEqual(tick.call_count, 2)
            run.assert_not_called()

    def test_quota_no_loop_or_fallback(self):
        self.submit()
        self.submit()
        (self.home / "mode").write_text("limit")
        with self.assertRaises(auto.auto_codex.RunError):
            self.q.work("run")
        self.assertFalse((self.home / "ran").exists())
        self.assertEqual(self.job()["state"], "paused")
        self.assertEqual(self.job(2)["state"], "queued")
        self.assertFalse(self.q.active())
        self.assertIn("90%", self.job()["result"])

    def test_bad_names_and_folder_replacement(self):
        (self.root.parent / "link").symlink_to(self.home)
        for bad in ("..", ".ssh", "link", "/", "a/b", "not-found", "a\x1b"):
            with self.subTest(bad=bad), self.assertRaises(auto.Notice):
                self.q.add(bad, "hello")
        for bad in ("   ", "a\x1b", "x"*4001):
            with self.assertRaises(auto.Notice):
                self.q.add(self.root.name, bad)
        self.submit()
        self.root.rename(self.home / "saved")
        self.root.mkdir()
        with self.assertRaises(auto.Notice):
            self.q.work("once")
        self.assertEqual(self.job()["state"], "paused")
        self.assertFalse((self.home / "ran").exists())

    def test_syntax_error_retry_once_only(self):
        self.submit()
        self.q.add("AuroraFiles", "retry")
        texts = iter(["(", "print(1)", "(", "("])
        def draft(root, drafts, *unused):
            Project(root, drafts).propose("hello.py", next(texts))
            return "作成しました"
        with patch.object(auto.auto_codex, "run", side_effect=draft) as run:
            self.q.work("once")
            self.assertEqual(self.job()["state"], "ready")
            self.assertEqual(run.call_count, 2)
            with self.assertRaises(auto.Notice):
                self.q.work("once")
            self.assertEqual(self.job(2)["state"], "paused")
            self.assertEqual(run.call_count, 4)
        self.assertFalse((self.root / "hello.py").exists())

    def test_hermes_clock_uses_same_queue(self):
        self.submit()
        with patch.object(auto.auto_hermes, "run", side_effect=lambda tick, stop: tick()):
            self.q.work("run-hermes")
        self.assertEqual(self.job()["state"], "ready")
        self.assertFalse(self.q.active())

    def test_install_only_pinned_hermes_scheduler(self):
        home = self.q.base / "hermes-install"
        def fake(args, **kwargs):
            env = kwargs["env"]
            self.assertEqual(env["HOME"], str(home))
            self.assertNotIn("OPENAI_API_KEY", env)
            self.assertTrue(kwargs["check"])
            if args[0] == "curl":
                Path(args[args.index("-o")+1]).write_bytes(b"fixture")
            if args[0] == "/bin/bash":
                self.assertEqual(args[args.index("--stage")+1], "venv")
                tool = home / "tools/uv-0.13.5-linux-arm64/uv"
                tool.parent.mkdir(parents=True)
                tool.touch()
        digest = auto.hashlib.sha256(b"fixture").hexdigest()
        with patch("sys.stdin.isatty", return_value=True), patch("builtins.input", return_value="y"), \
                patch.object(auto, "DIGEST", digest), patch.object(auto.auto_hermes, "check"), \
                patch.object(subprocess, "run", side_effect=fake) as installer:
            auto.install_hermes(self.q)
        commands = [call.args[0] for call in installer.call_args_list]
        self.assertEqual(commands[2][-1], auto.REVISION)
        self.assertEqual(commands[3], ["git", "checkout", "--detach", auto.REVISION])
        self.assertIn("--frozen", commands[-1])
        self.assertIn("--no-build", commands[-1])

    def test_installer_rejects_other_bytes_before_running(self):
        def fake(args, **kwargs):
            self.assertEqual(args[0], "curl")
            self.assertNotEqual(kwargs["env"]["HOME"], str(self.home))
            self.assertNotIn("OPENAI_API_KEY", kwargs["env"])
            Path(args[args.index("-o")+1]).write_text("untrusted")
        with patch("sys.stdin.isatty", return_value=True), patch("builtins.input", return_value="y"), \
                patch.object(subprocess, "run", side_effect=fake) as installer, self.assertRaises(auto.Notice):
            auto.install_hermes(self.q)
        self.assertEqual(installer.call_count, 1)


if __name__ == "__main__":
    unittest.main()
