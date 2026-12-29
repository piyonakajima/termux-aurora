"""Stage geometry and visibility tests. No live X server needed."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))
from layout import profile
from model import dock_metrics
from stage import CSS, Gtk, Stage, geometry, stage_available


class StageTests(unittest.TestCase):
    def test_cover_and_short_screens(self):
        Gtk.CssProvider().load_from_data(CSS)
        for size in [(420, 860), (799, 680), (1080, 2400), (1280, 400)]:
            self.assertFalse(stage_available(*size))
        for width, height in [(800, 480), (970, 960), (1440, 960), (2208, 1768)]:
            self.assertTrue(stage_available(width, height))
            for dpi in (90, 110, 144, 192):
                screen = profile(width, height, dpi)
                bottom = dock_metrics(width, height, screen.dpi, False)[3] + 18
                for count in (1, 2, 25):
                    left, y, length, icon, card = geometry(
                        width, height, screen.bar, bottom, screen.dpi, count)
                    self.assertLessEqual(left, width // 7)
                    self.assertGreater(y, screen.bar)
                    self.assertLess(y + length, height - bottom)
                    self.assertGreater(card, icon)
                    self.assertGreaterEqual(length, card)

    @patch("stage.reserve")
    @patch("stage.Card")
    def test_reserve_only_for_visible_windows(self, card, reserve):
        stage = Stage.__new__(Stage)
        stage.reserve_panel = reserve
        stage.window, stage.wm, stage.box = Mock(), Mock(), Mock()
        stage.schedule_fit, stage.focus = Mock(), Mock()
        stage.left, stage.pending, stage.cards = 0, 0, {}
        stage.bounds = stage.active = None
        stage.wm.get_active_window.return_value = None
        client, panel = Mock(), Mock()
        client.is_skip_tasklist.return_value = False
        panel.is_skip_tasklist.return_value = True
        stage.wm.get_windows.return_value = [panel]
        stage.layout(True, 1440, 960, 34, 102, 110)
        self.assertEqual(stage.left, 0)
        stage.wm.get_windows.return_value = [panel, client]
        stage.refresh()
        stage.refresh()
        card.assert_called_once_with(client, stage.box, stage.focus, stage.schedule)
        reserve.assert_called_once_with(stage.window, 1440, left=128, height=960)
        self.assertEqual(stage.left, 128)
        stage.layout(True, 1080, 2400, 80, 132, 110)
        self.assertEqual(stage.left, 0)
        stage.window.hide.assert_called_once()
        card.return_value.destroy.assert_called_once()
        self.assertEqual(stage.schedule_fit.call_count, 2)


if __name__ == "__main__":
    unittest.main()
