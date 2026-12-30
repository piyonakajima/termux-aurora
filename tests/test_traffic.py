"""Exercise the desktop meter with a real FIFO and synthetic byte counters."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))
from traffic import TrafficMeter, short_rate


class TestTraffic(unittest.TestCase):
    def setUp(self):
        self.now = self.enterContext(patch("traffic.monotonic", return_value=10.0))
        self.pipe = Path(self.enterContext(tempfile.TemporaryDirectory())) / "traffic"
        os.mkfifo(self.pipe)
        with patch.dict(os.environ, AURORA_TRAFFIC=str(self.pipe)):
            self.meter = TrafficMeter()
            self.assertNotIn("AURORA_TRAFFIC", os.environ)
        self.addCleanup(self.meter.stream.close)
        self.fd = os.open(self.pipe, os.O_WRONLY | os.O_NONBLOCK)
        self.addCleanup(os.close, self.fd)

    def feed(self, data):
        os.write(self.fd, data)
        return self.meter.poll()

    def test_split_and_batched_records(self):
        self.assertEqual(self.meter.poll(), ("…", "…"))
        self.assertEqual(self.feed(b"1000 0 0\n2000 155"), ("…", "…"))
        self.assertEqual(self.feed(b"000 15625\n"), ("1.24M", "125k"))
        self.assertIn("1.24Mbps", self.meter.detail())
        self.assertIn("125kbps", self.meter.detail())
        self.assertEqual(self.feed(b"3000 156000 15625\n3500 156000 15675\n"), ("0", "800"))
        self.assertIn("1.24Mbps", self.meter.detail())

    def test_idle_stale_and_resumed(self):
        self.assertEqual(self.feed(b"1000 0 0\n2000 0 0\n"), ("0", "0"))
        self.now.return_value += 5
        self.assertEqual(self.meter.poll(), ("N/A", "N/A"))
        self.assertIn("aurora doctor", self.meter.detail())
        self.assertEqual(self.feed(b"3000 9000000 9000000\n"), ("…", "…"))
        self.assertEqual(self.feed(b"4000 9000000 9000001\n"), ("0", "8"))

    def test_bad_input_does_not_refresh_readings(self):
        self.feed(b"1000 0 0\n2000 1 2\n")
        self.now.return_value += 4
        self.assertEqual(self.feed(b"3000 -1 3\n3000 2 3 extra\n" + b"9" * 100), ("8", "16"))
        self.now.return_value += 1
        self.assertEqual(self.feed(b"\n"), ("N/A", "N/A"))

    def test_counter_and_time_discontinuities(self):
        for record in (b"3000 0 3", b"3000 3 0", b"1900 3 3", b"2001 3 3", b"8000 3 3"):
            with self.subTest(record=record):
                self.assertEqual(self.feed(b"1000 0 0\n2000 1 2\n"), ("8", "16"))
                self.assertEqual(self.feed(record + b"\n"), ("…", "…"))

    def test_receive_peak_expires_after_one_minute(self):
        self.feed(b"1000 0 0\n2000 155000 0\n")
        self.feed(b"".join(f"{ts} 155000 0\n".encode() for ts in range(3000, 62000, 1000)))
        self.assertIn("1.24Mbps", self.meter.detail())
        self.feed(b"62000 155000 0\n")
        self.assertNotIn("1.24Mbps", self.meter.detail())

    def test_invalid_sources(self):
        file = self.pipe.with_name("regular")
        file.write_bytes(b"1000 0 0\n2000 1 2\n")
        link = self.pipe.with_name("link")
        link.symlink_to(self.pipe)
        for path in (file, link, self.pipe.with_name("missing")):
            with self.subTest(path=path), patch.dict(os.environ, AURORA_TRAFFIC=str(path)):
                self.assertEqual(TrafficMeter().poll(), ("N/A", "N/A"))

    def test_compact_si_units(self):
        for value, expected in ((999, "999"), (1000, "1.00k"), (999500, "1.00M"),
                                (12500000, "12.5M"), (10**9, "1.00G"), (10**12, ">999G")):
            self.assertEqual(short_rate(value), expected)
