"""Probe only the generated page. No display, browser, or external host needed."""
import errno
import io
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))
import firefox_probe as probe


class RenderingTests(unittest.TestCase):
    def setUp(self):
        self.spawn = self.enterContext(patch("firefox_probe.subprocess.Popen"))
        self.firefox = self.spawn.return_value.__enter__.return_value
        self.firefox.returncode = 0
        self.out = self.enterContext(patch("sys.stdout", new=io.StringIO()))

    def test_fresh_profiles_no_x11_and_fixed_page_even_after_font_crash(self):
        prefs = []

        def result(timeout):
            args, kwargs = self.spawn.call_args
            cmd = args[0]
            self.assertTrue(cmd[-1].startswith("data:text/html"))
            self.assertNotIn("http", cmd[-1])
            self.assertIn("--no-remote", cmd)
            self.assertTrue(kwargs["start_new_session"])
            self.assertNotIn("DISPLAY", kwargs["env"])
            self.assertNotIn("MOZ_DISABLE_CONTENT_SANDBOX", kwargs["env"])
            home = Path(kwargs["env"]["HOME"])
            prefs.append((home / "profile/user.js").read_text())
            (home / "page.png").touch()
            if len(prefs) == 1:
                return b"[GFX1]: no fonts - init: 1 fonts: 247 loader: 0 private", None
            return b"private", None

        self.firefox.communicate.side_effect = result
        with patch.object(probe, "painted", return_value=True):
            self.assertEqual(probe.main(), 1)
        self.assertEqual(prefs[1], prefs[0] + probe.NO_SHARED_LIST)
        homes = [call.kwargs["cwd"] for call in self.spawn.call_args_list]
        self.assertNotEqual(*homes)
        self.assertFalse(any(home.exists() for home in homes))
        output = self.out.getvalue()
        self.assertNotIn("private", output)
        self.assertIn("FONT", output)
        self.assertIn("OK", output)
        self.assertIn("youtube --compat", output)

    def test_exit_details_are_allowlisted_and_never_expose_logs(self):
        self.firefox.returncode = -11
        self.firefox.communicate.return_value = (
            b'private/path expected absolute path: "--shm-helper"\n'
            b'Sandbox: seccomp sandbox violation: private exited on signal 31', None)
        self.assertEqual(probe.main("--youtube"), 1)
        self.assertEqual(self.spawn.call_count, 1)
        output = self.out.getvalue()
        for value in ("SIGNAL 11", "PNG=なし", "SYSVIPC", "SECCOMP", "child-signal=31",
                      "Firefox 描画（YouTube 互換）  EXIT"):
            self.assertIn(value, output)
        self.assertNotIn("private", output)

    def test_fold_parent_succeeded_but_child_sigsys_left_no_image(self):
        self.firefox.communicate.return_value = (b"process 112 exited on signal 11\n"
                                                b"process 123 exited on signal 31: private", None)
        self.assertEqual(probe.main("--youtube"), 76)
        output = self.out.getvalue()
        self.assertIn("code=0 PNG=なし child-signal=11 child-signal=31", output)
        self.assertIn("Firefox 描画（YouTube 互換）  SIGSYS", output)
        self.assertNotIn("private", output)
        # A stale warning must never force a retry after successful rendering.
        with patch("pathlib.Path.is_file", return_value=True), patch.object(probe, "painted", return_value=True):
            self.assertEqual(probe.main("--youtube"), 0)

    def test_main_sigsys_reports_no_arguments(self):
        self.firefox.returncode = -signal.SIGSYS
        self.firefox.communicate.return_value = (
            b"Sandbox: seccomp sandbox violation: pid 1234, tid 1234, syscall 291, args private", None)
        self.assertEqual(probe.main("--desktop"), 76)
        self.assertIn("SECCOMP syscall=291", self.out.getvalue())
        self.assertNotIn("private", self.out.getvalue())
        self.assertNotIn("1234", self.out.getvalue())

    def test_missing_image_and_failure_after_rendering_are_distinct(self):
        self.firefox.communicate.return_value = (b"Failure taking screenshot: private", None)
        self.assertEqual(probe.main("--desktop"), 1)
        self.assertIn("code=0 PNG=なし SCREENSHOT", self.out.getvalue())
        self.assertIn("NO_IMAGE", self.out.getvalue())
        self.assertNotIn("private", self.out.getvalue())
        self.firefox.returncode = 7
        with patch("pathlib.Path.is_file", return_value=True), patch.object(probe, "painted", return_value=True):
            self.assertEqual(probe.main("--desktop"), 1)
        self.assertIn("code=7 PNG=描画済み", self.out.getvalue())
        self.assertIn("Firefox 描画（標準）  EXIT", self.out.getvalue())

    def test_check_reports_both_but_launch_only_requires_selected_mode(self):
        with patch.object(probe, "attempt", side_effect=["EXIT", "OK", "OK"]) as attempt:
            self.assertEqual(probe.main("--check"), 1)
            self.assertEqual(probe.main("--youtube"), 0)
        self.assertEqual([call.kwargs["youtube"] for call in attempt.call_args_list],
                         [False, True, True])

    def test_youtube_probe_matches_compatibility_preferences_in_disposable_home(self):
        import browser
        with tempfile.TemporaryDirectory() as tmp, patch.object(browser, "CONFIG", Path(tmp)):
            seed = browser.compatibility_profile(144, youtube=True, recovery=True)
            actual = (seed / "user.js").read_text().splitlines()

        def render(timeout):
            args, kwargs = self.spawn.call_args
            self.assertTrue(args[0][-1].startswith("data:"))
            self.assertNotIn("youtube.com", str(args))
            self.assertEqual(kwargs["env"]["GDK_GL"], "disable")
            self.assertNotIn("MOZ_DISABLE_CONTENT_SANDBOX", kwargs["env"])
            home = Path(kwargs["env"]["HOME"])
            prefs = (home / "profile/user.js").read_text().splitlines()
            self.assertIn('user_pref("javascript.options.ion", false);', prefs)
            self.assertIn(probe.NO_SHARED_LIST.strip(), prefs)
            self.assertTrue(set(prefs) <= set(actual))
            (home / "page.png").touch()
            return b"", None

        self.firefox.communicate.side_effect = render
        with patch.object(probe, "painted", return_value=True):
            self.assertEqual(probe.main("--youtube"), 0)
        self.assertEqual(self.spawn.call_count, 1)
        self.assertFalse(self.spawn.call_args.kwargs["cwd"].exists())

    def test_os_errors_label_stage_and_never_print_exception_or_path(self):
        self.firefox.communicate.return_value = (b"", None)
        for stage, target in (("temp", "tempfile.TemporaryDirectory"),
                              ("profile", "pathlib.Path.mkdir"),
                              ("prefs", "pathlib.Path.write_text"),
                              ("launch", "subprocess.Popen"),
                              ("wait", None),
                              ("image", "pathlib.Path.is_file")):
            exc = OSError(errno.ENOSYS, "private message", "/private/path")
            injection = (patch(target, side_effect=exc) if target else
                         patch.object(self.firefox, "communicate", side_effect=exc))
            with self.subTest(stage=stage), injection:
                self.out.truncate(0)
                self.out.seek(0)
                self.assertEqual(probe.main("--youtube"), 1)
                output = self.out.getvalue()
                self.assertIn(f"errno=38 stage={stage}", output)
                self.assertIn("Firefox 描画（YouTube 互換）  ERROR", output)
                self.assertNotIn("private", output)

    def test_cleanup_reports_both_errors_and_preserves_sigsys_exit(self):
        self.firefox.communicate.return_value = (b"process 123 exited on signal 31", None)
        self.spawn.return_value.__exit__.side_effect = OSError(38, "private")
        original = tempfile.TemporaryDirectory.cleanup

        def cleanup(tmp):
            original(tmp)
            raise OSError(38, "private", "/private/path")

        with patch.object(tempfile.TemporaryDirectory, "cleanup", cleanup):
            self.assertEqual(probe.main("--youtube"), 76)
            output = self.out.getvalue()
            for detail in ("child-signal=31", "stage=close", "stage=cleanup", "SIGSYS"):
                self.assertIn(detail, output)
            self.assertNotIn("private", output)
            with patch.object(probe, "attempt", return_value="OK"):
                self.assertEqual(probe.main("--desktop"), 1)

    def test_retry_only_chdir_enosys_in_login_directory_keeps_fresh_home(self):
        def start(cmd, **options):
            if "cwd" in options:
                raise OSError(errno.ENOSYS, "private", options["cwd"])
            return self.spawn.return_value

        self.spawn.side_effect = start
        self.firefox.communicate.return_value = (b"", None)
        with patch.object(Path, "cwd", return_value=Path("/home/aurora")), \
                patch.object(Path, "home", return_value=Path("/home/aurora")), \
                patch.object(Path, "is_file", return_value=True), \
                patch.object(probe, "painted", return_value=True):
            self.assertEqual(probe.main("--youtube"), 0)
        first, retry = self.spawn.call_args_list
        self.assertNotIn("cwd", retry.kwargs)
        self.assertEqual(first.args, retry.args)
        self.assertEqual(first.kwargs, dict(retry.kwargs, cwd=first.kwargs["cwd"]))
        home = first.kwargs["cwd"]
        self.assertEqual(retry.kwargs["env"]["HOME"], str(home))
        self.assertTrue(home.is_absolute())
        self.assertFalse(home.exists())
        self.assertIn(str(home / "profile"), retry.args[0])
        self.assertIn(str(home / "page.png"), retry.args[0])
        self.assertIn("stage=launch-cwd", self.out.getvalue())
        self.assertNotIn("private", self.out.getvalue())
        self.assertNotIn(str(home), self.out.getvalue())

    def test_no_retry_for_exec_errors_other_errno_or_project_directory(self):
        home = Path("/home/aurora")
        for cwd, number, executable in ((home, errno.ENOSYS, True),
                                        (home, errno.EACCES, False),
                                        (home / "project", errno.ENOSYS, False)):
            def start(cmd, **options):
                raise OSError(number, "private", cmd[0] if executable else options["cwd"])

            with self.subTest(cwd=cwd, number=number), patch.object(Path, "cwd", return_value=cwd), \
                    patch.object(Path, "home", return_value=home):
                self.spawn.reset_mock()
                self.spawn.side_effect = start
                self.assertEqual(probe.main("--youtube"), 1)
                self.spawn.assert_called_once()
        self.assertNotIn("private", self.out.getvalue())

    def test_timeout_kills_only_diagnostic_group(self):
        self.firefox.pid = 12345
        self.firefox.communicate.side_effect = subprocess.TimeoutExpired("private", 38)
        with tempfile.TemporaryDirectory() as tmp, patch("firefox_probe.os.killpg") as kill:
            self.assertEqual(probe.attempt(Path(tmp), True), "TIMEOUT")
            kill.assert_called_once_with(12345, signal.SIGKILL)

    def test_double_font_failure_checks_real_files_before_suggesting_private_build(self):
        with patch.object(probe, "attempt", return_value="FONT"), \
                patch("pathlib.Path.is_file", return_value=True), \
                patch("firefox_probe.subprocess.run") as query:
            query.return_value.stdout = b"private latin\nprivate CJK\n"
            self.assertEqual(probe.main(), 1)
            self.assertEqual(query.call_args.args[0][-2:], list(probe.FONTS))
            self.assertIn("起動メニューの 11", self.out.getvalue())
            self.assertNotIn("private", self.out.getvalue())

    def test_missing_fonts_and_timeout_do_not_blame_proot(self):
        with patch.object(probe, "attempt", return_value="FONT"), \
                patch("pathlib.Path.is_file", return_value=False) as exists, \
                patch("firefox_probe.subprocess.run") as query:
            self.assertEqual(probe.main(), 1)
            query.assert_not_called()
            self.assertIn("標準フォントが不足", self.out.getvalue())
            exists.return_value = True
            query.side_effect = subprocess.TimeoutExpired("private", 5)
            self.assertEqual(probe.main(), 1)
            self.assertIn("読み込みを確認できません", self.out.getvalue())
            self.assertNotIn("起動メニューの 11", self.out.getvalue())
            self.assertNotIn("private", self.out.getvalue())

    def test_blank_image_and_error_pages_are_not_success(self):
        import gi
        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import GdkPixbuf
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "page.png"
            image = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, True, 8, 90, 40)
            for color in (0xffffffff, 0x00ff00ff):
                image.fill(color)
                image.savev(str(path), "png", [], [])
                self.assertFalse(probe.painted(path))
            image.new_subpixbuf(0, 0, 12, 15).fill(0x000000ff)
            image.savev(str(path), "png", [], [])
            self.assertTrue(probe.painted(path))


if __name__ == "__main__":
    unittest.main()
