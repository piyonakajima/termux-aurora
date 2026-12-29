"""Probe only the generated page. No display, browser, or external host needed."""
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
