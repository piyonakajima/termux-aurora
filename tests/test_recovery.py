"""Exercise the recovery desktop without a live X server or a user profile."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))
from popover import Menu
from recovery import Desktop


class TestRecovery(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("recovery.tk.Tk"))
        self.enterContext(patch("recovery.tk.Toplevel", side_effect=lambda *a, **kw: Mock()))
        self.enterContext(patch("recovery.tk.Canvas", side_effect=lambda *a, **kw: Mock()))
        self.enterContext(patch("popover.glass", return_value=Mock()))
        self.enterContext(patch("recovery.DPI", 110))
        self.enterContext(patch("builtins.print"))
        cfg = self.enterContext(tempfile.TemporaryDirectory())
        self.cfg = Path(cfg)
        self.enterContext(patch("recovery.CONFIG", self.cfg))
        with patch.dict(sys.modules, {"xscreen": None}):
            self.desktop = Desktop()
        self.desktop.bar.tk.call.return_value = 38

    def test_panels_fit(self):
        d = self.desktop
        for w, h in ((320, 640), (662, 800), (1280, 800), (1920, 320),
                     (1080, 2400), (2208, 1768)):
            with self.subTest(width=w, height=h):
                d.dimensions = (w, h)
                d.layout()
                self.assertLess(d.home_end, d.find_x - d.spacing // 2)
                for _, x, y, width, height in d.regions:
                    self.assertGreaterEqual(min(x, y), 0)
                    self.assertLessEqual(x + width, w)
                    self.assertLessEqual(y + height, h)
                for controls in (False, True):
                    menu = Menu(d, Mock(), controls)
                    self.assertLess(menu.items[-1][0] + menu.row, h - d.view.bar)
                    menu.close()

    def test_native_clock_reserves_room_for_fallback_fonts(self):
        d = self.desktop
        d.root.tk.call.assert_called_with("tk", "scaling", 110 / 72)
        d.dimensions = (2048, 1800)
        d.bar.tk.call.return_value = 350
        d.layout()
        clock_left = d.w - round(12 * d.view.scale) - 350
        self.assertLessEqual(d.control_x + d.spacing // 2, clock_left)
        self.assertLess(d.shortcuts[-1][1], d.find_x - d.spacing // 2)

    def test_control_center_persists_flags(self):
        d = self.desktop
        d.dimensions = (1280, 800)
        d.layout()
        original = d.size
        with patch.object(d, "paint"):
            for i, key in ((1, "night"), (2, "compact")):
                for expected in (True, False):
                    menu = Menu(d, Mock(), controls=True)
                    menu.highlight(i)
                    menu.choose()
                    self.assertEqual((self.cfg / key).exists(), expected)
                    if key == "compact":
                        self.assertEqual(d.size < original, expected)

    def test_picker_survives_keyboard_resize(self):
        d = self.desktop
        d.screen = Mock()
        d.screen.size.side_effect = [(1080, 2300), (1080, 400), (1080, 1300), (1080, 1300)]
        d.tick()
        d.picker = Mock()
        d.tick()
        d.tick()
        self.assertEqual(d.h, 2300)
        d.tick()
        self.assertEqual(d.h, 1300)
        d.picker.destroy.assert_not_called()
        d.picker.geometry.assert_called_once()
        d.screen.fit_windows.assert_called_with(d.w, d.h, d.view.bar, d.regions[-1][-1] + 18)


if __name__ == "__main__":
    unittest.main()
