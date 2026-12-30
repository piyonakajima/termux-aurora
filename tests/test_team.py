"""Test project routing without signing in or invoking any AI client."""
import contextlib
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))
import team


class Workspace(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.project = self.home / "画面 #S #(touch marker) $(echo invalid) ' ;"
        self.project.mkdir()
        self.enterContext(patch.dict(os.environ, HOME=str(self.home)))
        os.environ.pop("TMUX", None)

    def test_home_and_canonical_project(self):
        with contextlib.chdir(self.home):
            self.assertEqual(team.project_dir(), self.home / "Projects")
            self.assertTrue((self.home / "Projects").is_dir())
        link = self.home / "alias"
        link.symlink_to(self.project)
        with contextlib.chdir(link):
            self.assertEqual(team.project_dir(), self.project)
        names = [team.server(p, m)[2] for p in (self.home, self.project) for m in ("pair", "mix")]
        self.assertEqual(len(set(names)), 4)

    def test_routes_use_argv_and_never_send_prompts(self):
        for mode, other in (("pair", "review"), ("mix", "claude")):
            with patch("team.subprocess.run", side_effect=[Mock(returncode=1), Mock(returncode=0)]) as run:
                attach = team.prepare(self.project, mode)
            self.assertEqual(attach[-3:], ["attach-session", "-t", "=" + mode])
            for call in run.call_args_list:
                self.assertEqual(call.kwargs["cwd"], self.project)
                self.assertNotIn(str(self.project), " ".join(call.args[0]))
                self.assertFalse(call.kwargs.get("shell"))
            create = run.call_args.args[0]
            tools = [create[i+1] for i, arg in enumerate(create) if arg == team.WRAPPER]
            self.assertEqual(tools, ["codex", other])
            self.assertEqual(create.count("new-window"), 2)
            self.assertNotIn("send-keys", create)
            self.assertIn("/bin/bash", create)
            self.assertIn("mouse", create)

    def test_resume_or_race_does_not_replace_a_session(self):
        with patch("team.subprocess.run", return_value=Mock(returncode=0)) as run:
            attach = team.prepare(self.project, "pair")
            run.assert_called_once()
            self.assertIn("has-session", run.call_args.args[0])
        with patch("team.subprocess.run", side_effect=[Mock(returncode=n) for n in (1, 1, 0)]):
            self.assertEqual(team.prepare(self.project, "pair"), attach)
        with patch("team.subprocess.run", return_value=Mock(returncode=1)):
            with self.assertRaises(RuntimeError):
                team.prepare(self.project, "pair")

    def test_preflight_never_starts_a_partial_team(self):
        with patch("team.prepare") as prepare, contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(team.main(["pair", ";"]), 2)
            self.assertEqual(team.main(["invalid"]), 2)
            with patch.dict(os.environ, TMUX="elsewhere"):
                self.assertEqual(team.main(["pair"]), 1)
            with patch("team.shutil.which", side_effect=lambda tool: tool != "claude"):
                self.assertEqual(team.main(["mix"]), 127)
                self.assertIn("aurora dev install claude", err.getvalue())
            prepare.assert_not_called()

    @unittest.skipUnless(shutil.which("tmux"), "tmux is covered in the Debian job")
    def test_real_tmux_with_inert_clients(self):
        self.enterContext(patch.dict(os.environ, TMUX_TMPDIR=str(self.home), SHELL="/bin/bash",
                                     TERM="xterm-256color"))
        wrapper = self.home / "dummy"
        wrapper.write_text('#!/bin/bash\npwd > "$HOME/$1"\nexec /bin/sleep 40\n')
        wrapper.chmod(0o700)
        self.enterContext(patch.object(team, "WRAPPER", str(wrapper)))
        for mode, second in (("pair", "review"), ("mix", "claude")):
            client = team.server(self.project, mode)
            try:
                attach = team.prepare(self.project, mode)
                panes = [*client, "list-windows", "-t", mode, "-F", "#W:#{pane_id}"]
                windows = subprocess.check_output(panes, text=True)
                self.assertEqual([row.split(":")[0] for row in windows.splitlines()],
                                 ["Codex", second.title(), "Bash"])
                self.assertEqual(team.prepare(self.project, mode), attach)
                self.assertEqual(subprocess.check_output(panes, text=True), windows)
                self.assertEqual(subprocess.check_output(
                    [*client, "show-options", "-v", "-t", mode, "mouse"], text=True).strip(), "on")
                for role in ("codex", second):
                    cwd = self.home / role
                    for _ in range(100):
                        if cwd.exists() and cwd.stat().st_size:
                            break
                        time.sleep(.02)
                    self.assertEqual(cwd.read_text().strip(), str(self.project))
                    cwd.unlink()
            finally:
                subprocess.run([*client, "kill-server"], stderr=subprocess.DEVNULL)


if __name__ == "__main__":
    unittest.main()
