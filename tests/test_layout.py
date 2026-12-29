"""Fold a session, including transient frames and high-density cover displays."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))
from layout import StableSize, profile, fit_rect, split_rect
from model import dock_metrics


class FoldTests(unittest.TestCase):
    def test_stable(self):
        s = StableSize()
        wide, cover = (2208, 1768), (1080, 2400)
        samples = [wide, cover, (10, 10), (0, 0), wide, cover, cover, cover, wide, wide]
        self.assertEqual([v for v in samples if s.changed(v)], [wide, cover, wide])
        s.reset(cover)
        self.assertFalse(s.changed(cover))

    def test_profiles(self):
        self.assertTrue(profile(1080, 2400, 110).cover)
        self.assertFalse(profile(2208, 1768, 110).cover)
        self.assertGreater(profile(1080, 2400, 110).bar, profile(420, 860, 110).bar)
        self.assertEqual(profile(1440, 960, 110).bar, 34)
        for width, height in ((420, 860), (360, 700), (1080, 2400), (2208, 1768), (1080, 360)):
            for dpi in (90, 110, 144, 192):
                view = profile(width, height, dpi)
                big = dock_metrics(width, height, view.dpi, False)
                small = dock_metrics(width, height, view.dpi, True)
                self.assertLess(small[0], big[0])
                self.assertLessEqual(big[2] + 10, width)
                self.assertLessEqual(big[3] + view.bar + 18, height // 2)

    def test_offscreen_windows(self):
        self.assertEqual(fit_rect((1040, 440, 900, 1100), 420, 860, 42, 70), (0, 42, 420, 748))
        self.assertEqual(fit_rect((100, 75, 800, 500), 1440, 960, 34, 102, 128), (128, 75, 800, 500))
        frame = (380, 170, 608, 480)
        self.assertEqual(fit_rect(frame, 1440, 960, 34, 102, 128), frame)

    def test_split_follows_longer_axis_and_excludes_panels(self):
        for area, halves in (
            ((1441, 960, 34, 102, 128), ((128, 34, 656, 824), (784, 34, 657, 824))),
            ((420, 861, 42, 70, 0), ((0, 42, 420, 374), (0, 416, 420, 375))),
            ((900, 960, 34, 102, 128), ((128, 34, 772, 412), (128, 446, 772, 412))),
        ):
            for second in (False, True):
                self.assertEqual(split_rect(*area, second), halves[second])


if __name__ == "__main__":
    unittest.main()
