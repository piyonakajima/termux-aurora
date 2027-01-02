"""Run using Debian's /usr/bin/python3. No Android or display required."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "desktop"))

from model import BASE, FOLDERS, APPS, dock_metrics, results, wallpaper, app_for
from defaults import setup
from browser import Browsers
from ui import Gtk, GdkPixbuf, dock_glass, icon, svg


class TestDesktop(unittest.TestCase):
    def test_fold(self):
        for width, height in [(320, 640), (395, 970), (820, 640), (1920, 1080),
                              (2208, 1768), (1920, 360), (1080, 2400)]:
            for dpi in [90, 110, 144, 192]:
                for compact in (False, True):
                    size, cell, w, h = dock_metrics(width, height, dpi, compact)
                    self.assertLessEqual(w, width - 10)
                    self.assertLessEqual(h + 60, height)
                    self.assertGreaterEqual(size, 24)
                    self.assertGreater(cell, size)
        for night in (True, False):
            self.assertEqual(svg(wallpaper(night), 360, 240).get_width(), 360)

    def test_glass_preserves_corners_and_wallpaper(self):
        wall = svg(wallpaper(False), 360, 240)
        before = wall.get_pixels()
        glass = dock_glass(wall, 10, 140, 338, 60)
        crop = wall.new_subpixbuf(10, 140, 338, 60).copy()
        self.assertEqual(before, wall.get_pixels())
        self.assertEqual(glass.get_pixels()[:4], crop.get_pixels()[:4])
        self.assertNotEqual(glass.get_pixels(), crop.get_pixels())

    def test_picker(self):
        entries = [(a.name, f"{a.name} {a.icon} {a.keywords}".casefold()) for a in APPS]
        self.assertEqual(results(entries, "FINDER")[0][0], "ファイル")
        self.assertEqual(results(entries, "ターミナル")[0][0], "ターミナル")
        self.assertEqual(results(entries, "ブラウザ WEB")[0][0], "Firefox")
        self.assertEqual(app_for("Thunar").icon, "files")
        self.assertIsNone(app_for(None))
        player = app_for("PiyoBandPlayer")
        self.assertIn(player, APPS)
        self.assertEqual(player.command, ("/opt/aurora/piyo-band-player",))
        self.assertEqual(icon(player.icon, 24).get_width(), 24)
        for query in ("MIDI", "Piyo Band", "ミディ", "ピヨバンド"):
            self.assertEqual(results(entries, query)[0][0], "Piyo Band Player")

    @patch("browser.subprocess.Popen")
    def test_browser_fallback(self, popen):
        for exit_code, elapsed in [(1, 2), (None, 13)]:
            desktop = Mock(w=1280, h=800)
            desktop.screen.browser.return_value = False
            browser = Browsers(desktop)
            popen.reset_mock()
            popen.return_value.poll.return_value = exit_code
            with patch("browser.monotonic", return_value=0):
                browser.open()
            self.assertIn("firefox-esr", popen.call_args.args[0])
            with patch("browser.monotonic", return_value=elapsed):
                browser.check(Browsers.FIREFOX)
                browser.check(Browsers.FIREFOX)
            self.assertEqual(popen.call_count, 2)
            self.assertEqual(popen.call_args.args[0][0], "links2")
            self.assertFalse(popen.return_value.kill.called)

    @patch("browser.subprocess.Popen")
    def test_browser_second_tap(self, popen):
        desktop = Mock(w=662, h=1240)
        desktop.screen.browser.return_value = False
        browser = Browsers(desktop)
        browser.open()
        browser.open()
        self.assertNotIn(Browsers.FIREFOX, browser.pending)
        self.assertEqual(popen.call_args.args[0][0], "links2")
        desktop.screen.browser.return_value = True
        browser.open()
        self.assertEqual(popen.call_count, 2)

    def test_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            setup(home)
            for name in FOLDERS:
                self.assertTrue((home / name).is_dir())
            xml = list(home.rglob("*.xml"))
            self.assertEqual(len(xml), 5)
            for path in xml:
                self.assertEqual(ET.parse(path).getroot().get("name"), path.stem)
            bookmark = home / ".config/gtk-3.0/bookmarks"
            bookmark.write_text("file:///tmp")
            setup(home)
            self.assertEqual(bookmark.read_text(), "file:///tmp")

    def test_assets(self):
        for path in (BASE / "icons").glob("*.svg"):
            icon(path.stem, 64)
        for day in range(1, 32):
            icon("calendar", 48, day)
        for css in [BASE / "shell.css", BASE / "theme/gtk.css"]:
            Gtk.CssProvider().load_from_data(b"\n".join(
                line for line in css.read_bytes().splitlines() if not line.startswith(b"@import")))
        with tempfile.TemporaryDirectory() as tmp:
            for kind in ("theme", "folders"):
                subprocess.run([sys.executable, BASE / kind / "build.py", Path(tmp) / kind],
                               check=True)
            files = list(Path(tmp).rglob("*.xpm"))
            self.assertEqual(len(files), 60)
            for path in files + list(Path(tmp).rglob("*.svg")):
                GdkPixbuf.Pixbuf.new_from_file(str(path))
        ET.parse(ROOT / "docs/preview.svg")


if __name__ == "__main__":
    unittest.main()
