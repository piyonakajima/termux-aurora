"""No display, installed AI CLI, credentials or network needed."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))
import agents


class TestDev(unittest.TestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.home = home
        self.enterContext(patch.dict(os.environ, {"HOME": str(home), "AURORA_DPI": "110",
                                                 "PATH": ".:relative::/usr/bin"}))
        self.spawn = self.enterContext(patch("agents.subprocess.Popen"))

    def gui(self, width=1280, height=800):
        root = Mock()
        root.winfo_screenwidth.return_value = width
        root.winfo_screenheight.return_value = height
        c = self.enterContext(patch("agents.tk.Canvas")).return_value
        c.winfo_width.return_value = min(width - 24, 460)
        c.winfo_height.return_value = min(height - 100, 480)
        c.canvasy.side_effect = lambda y: y
        face = self.enterContext(patch("agents.font.Font")).return_value
        face.measure.side_effect = lambda text: len(text) * 10
        return agents.Launcher(root)

    def test_folder_is_not_a_command(self):
        folder = self.home / "空 白 ' & $(echo text);"
        folder.mkdir()
        for tool in agents.TOOLS:
            agents.launch(tool, folder, 1080, 2400, 144)
            argv = self.spawn.call_args.args[0]
            self.assertEqual(argv[-2:], ["--run", tool])
            self.assertEqual(argv[0], "/usr/bin/xterm")
            self.assertFalse(any(str(folder) in arg for arg in argv))
            opts = self.spawn.call_args.kwargs
            self.assertFalse(opts.get("shell", False))
            self.assertEqual(opts["cwd"], folder)
            self.assertEqual(opts["env"]["PWD"], str(folder))
            search = opts["env"]["PATH"].split(":")
            self.assertEqual(search[0], str(self.home / ".local/bin"))
            self.assertTrue(all(os.path.isabs(p) for p in search))
        agents.launch("bash", folder, 320, 640, 144)
        self.assertEqual(self.spawn.call_args.args[0][-3:], ["-e", "/bin/bash", "-i"])

    def test_terminal_pauses_only_on_interactive_failure(self):
        with patch("agents.subprocess.run") as run, patch("agents.sys.stdin.isatty", return_value=True), \
                patch("builtins.print"), patch("builtins.input", return_value="") as pause:
            self.assertEqual(agents.run_tool("other"), 2)
            run.assert_not_called()
            run.return_value = subprocess.CompletedProcess([], 0)
            self.assertEqual(agents.run_tool("codex"), 0)
            run.assert_called_once_with(["/usr/local/bin/aurora-dev", "codex"])
            pause.assert_not_called()
            run.return_value = subprocess.CompletedProcess([], 7)
            self.assertEqual(agents.run_tool("claude"), 7)
            pause.assert_called_once()
            run.side_effect = FileNotFoundError()
            self.assertEqual(agents.run_tool("tmux"), 127)

    def test_optional_install_and_folder_selection(self):
        with patch("agents.shutil.which", return_value=None) as which:
            gui = self.gui()
            self.assertTrue((self.home / "Projects").is_dir())
            gui.activate("claude")
            self.assertIn("aurora dev install", gui.message)
            self.spawn.assert_not_called()
            with patch("agents.filedialog.askdirectory", side_effect=["", str(self.home)]):
                gui.activate("project")
                self.assertEqual(gui.project, self.home / "Projects")
                gui.activate("project")
                self.assertEqual(gui.project, self.home)
            which.return_value = "/usr/bin/claude"
            gui.activate("refresh")
            self.assertNotIn("cmux", gui.targets)
            self.assertEqual(self.spawn.call_args.args[0][-1], "status")
            self.spawn.reset_mock()
            gui.activate("claude")
            self.assertEqual(self.spawn.call_args.kwargs["cwd"], self.home)
            self.assertEqual(self.spawn.call_args.args[0][-1], "claude")

    def test_files_mode_reuses_codex_package(self):
        with patch("agents.shutil.which", side_effect=lambda cmd, **kw: cmd == "codex"):
            gui = self.gui()
            self.assertTrue(gui.available["files"])
            gui.auth_status = 0
            gui.activate("files")
            self.assertEqual(self.spawn.call_args.args[0][-2:], ["--run", "files"])
            self.assertIn("/exit", gui.message)

    def test_team_checks_login_before_launch_and_resumes_after_success(self):
        with patch("agents.shutil.which", return_value="/usr/bin/tool"), patch("agents.BrowserLogin") as dialog:
            gui = self.gui()
            self.assertEqual(self.spawn.call_args.kwargs["stdout"], subprocess.DEVNULL)
            self.spawn.return_value.poll.return_value = 1
            gui.check_status()
            self.assertEqual(gui.auth_status, 1)
            gui.activate("pair")
            gui.activate("pair")
            dialog.assert_called_once()
            self.assertEqual(gui.pending, "pair")
            self.spawn.return_value.poll.return_value = 0
            gui.finish_login()
            gui.check_status()
            self.assertEqual(self.spawn.call_args.args[0][-2:], ["--run", "pair"])
            self.assertIsNone(gui.pending)
            gui.activate("mix")
            self.assertEqual(self.spawn.call_args.args[0][-2:], ["--run", "mix"])

    def test_cancel_does_not_launch_an_agent(self):
        with patch("agents.shutil.which", return_value="/usr/bin/tool"), patch("agents.BrowserLogin"):
            gui = self.gui()
            gui.activate("mix")
            self.spawn.return_value.poll.return_value = 1
            gui.check_status()
            self.assertEqual(gui.pending, "mix")
            gui.finish_login(cancelled=True)
            self.spawn.return_value.poll.return_value = 0
            gui.check_status()
            self.assertFalse(gui.pending)
            self.assertTrue(all(call.args[0][-1] == "status" for call in self.spawn.call_args_list))

    def test_wait_for_status_and_never_reauthenticate_an_existing_account(self):
        with patch("agents.shutil.which", return_value="/usr/bin/tool"), patch("agents.BrowserLogin") as dialog:
            for status in (0, 2):
                gui = self.gui()
                gui.activate("login")
                self.spawn.return_value.poll.return_value = status
                gui.check_status()
                dialog.assert_not_called()
                self.assertIsNone(gui.waiting)

    def test_fallback_is_explicit_and_retains_the_requested_action(self):
        owner = Mock(pending="pair")
        gui = agents.BrowserLogin.__new__(agents.BrowserLogin)
        gui.window, gui.owner, gui.stop = Mock(), owner, Mock()
        with patch("agents.DeviceLogin") as device:
            gui.use_device()
        gui.stop.assert_called_once()
        gui.window.destroy.assert_called_once()
        device.assert_called_once_with(owner)
        self.assertEqual(owner.login, device.return_value)
        self.assertEqual(owner.pending, "pair")

    def test_only_fixed_device_request_goes_to_the_host(self):
        pipe = self.home / "pipe"
        self.enterContext(patch.dict(os.environ, AURORA_CAST=str(pipe)))
        self.assertFalse(agents.device_page())
        pipe.write_text("unchanged")
        self.assertFalse(agents.device_page())
        self.assertEqual(pipe.read_text(), "unchanged")
        pipe.unlink()
        os.mkfifo(pipe, mode=0o600)
        self.assertFalse(agents.device_page())
        fd = os.open(pipe, os.O_RDWR | os.O_NONBLOCK)
        self.addCleanup(os.close, fd)
        self.assertTrue(agents.device_page())
        self.assertEqual(os.read(fd, 256), b"D")
        self.assertNotIn("AURORA_CAST", agents.project_env(self.home))

    def device_dialog(self):
        dialog = agents.DeviceLogin.__new__(agents.DeviceLogin)
        dialog.window, dialog.info, dialog.owner = Mock(), Mock(), Mock(dpi=144)
        dialog.process = Mock()
        dialog.process.poll.return_value = None
        dialog.browser = None
        dialog.last_request = -10
        return dialog

    def test_android_request_does_not_confirm_launch_or_block_other_actions(self):
        dialog = self.device_dialog()
        with patch("agents.device_page", return_value=True) as send, \
                patch("agents.monotonic", return_value=10), patch("agents.LoginBrowser") as firefox:
            dialog.open_page()
            self.assertIn("開かなければ", dialog.info.configure.call_args.kwargs["text"])
            dialog.open_page()
            dialog.window.clipboard_clear.assert_not_called()
            dialog.copy_url()
            dialog.window.clipboard_append.assert_called_once_with("https://auth.openai.com/codex/device")
            dialog.open_firefox()
            dialog.open_firefox()
            firefox.assert_called_once_with("https://auth.openai.com/codex/device", 144, dialog.window)
            send.assert_called_once_with()
            dialog.owner.finish_login.assert_not_called()
            dialog.destroyed(Mock(widget=dialog.window))
            firefox.return_value.close.assert_called_once_with()

    def test_failed_device_launch_keeps_code_and_allows_retry(self):
        dialog = self.device_dialog()
        with patch("agents.device_page", return_value=False):
            dialog.open_page()
            self.assertIn("コピー", dialog.info.configure.call_args.kwargs["text"])
        dialog.window.clipboard_append.side_effect = agents.tk.TclError()
        dialog.copy_url()
        self.assertIn("コピーできません", dialog.info.configure.call_args.kwargs["text"])
        with patch("browser.login_firefox", side_effect=[OSError(), Mock(), Mock()]) as launch:
            dialog.open_firefox()
            self.assertFalse(launch.call_args.args[1].exists())
            dialog.open_firefox()
            profile = launch.call_args.args[1]
            self.assertTrue(profile.exists())
            dialog.browser.process.poll.return_value = 1
            dialog.poll()
            self.assertFalse(profile.exists())
            dialog.open_firefox()
            self.assertEqual(launch.call_count, 3)
            dialog.process.terminate.assert_not_called()
            dialog.browser.process.poll.return_value = 0
            dialog.destroyed(Mock(widget=dialog.window))
            dialog.owner.finish_login.assert_not_called()

    def test_targets_fit_cover_and_tiny_viewports(self):
        for w, h in ((320, 640), (1080, 2400), (2208, 1768), (720, 320)):
            with self.subTest(width=w, height=h):
                gui = self.gui(w, h)
                self.assertEqual(set(gui.targets), {*agents.TOOLS, "refresh", "project", "bash", "login"})
                self.spawn.reset_mock()
                placed = []
                for left, top, right, end in gui.targets.values():
                    self.assertTrue(0 <= left < right <= gui.canvas.winfo_width())
                    self.assertTrue(0 <= top < end <= gui.content)
                    for x1, y1, x2, y2 in placed:
                        self.assertTrue(right <= x1 or left >= x2 or end <= y1 or top >= y2)
                    placed.append((left, top, right, end))
                left, top, right, end = gui.targets["bash"]
                event = Mock(x=(left+right)//2, y=(top+end)//2)
                gui.press(event)
                gui.drag(Mock(y=event.y - 60))
                gui.release(event)
                self.spawn.assert_not_called()
                gui.press(event)
                gui.release(event)
                self.spawn.assert_called_once()
                self.spawn.reset_mock()


if __name__ == "__main__":
    unittest.main()
