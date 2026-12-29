"""Test the two fixed cast requests without Android, a TV or an X server."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))
import cast


class TestCast(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "cast"
        self.enterContext(patch.dict(os.environ, AURORA_CAST=str(self.path)))

    def test_fixed_actions_only(self):
        os.mkfifo(self.path, 0o600)
        self.assertFalse(cast.request(b"T"))  # no listener, must not block
        fd = os.open(self.path, os.O_RDWR | os.O_NONBLOCK)
        self.addCleanup(os.close, fd)
        for invalid in (b"C", b"Y", b"", b"GT", "T", b"\n", b"am start"):
            self.assertFalse(cast.request(invalid))
        self.assertTrue(cast.request(b"T"))
        self.assertTrue(cast.request(b"G"))
        self.assertEqual(os.read(fd, 32), b"TG")

    def test_missing_pipe_and_files(self):
        self.assertFalse(cast.request(b"G"))
        self.path.write_text("keep")
        self.assertFalse(cast.request(b"T"))
        self.assertEqual(self.path.read_text(), "keep")
        self.path.unlink()
        target = self.path.with_name("fifo")
        os.mkfifo(target, 0o600)
        fd = os.open(target, os.O_RDWR | os.O_NONBLOCK)
        self.addCleanup(os.close, fd)
        self.path.symlink_to(target)
        self.assertFalse(cast.request(b"G"))
        os.environ.pop("AURORA_CAST")
        self.assertFalse(cast.request(b"T"))

    def test_no_launch_on_open(self):
        for w, h in ((320, 640), (1080, 2400), (2208, 1768), (960, 320)):
            with self.subTest(width=w, height=h), patch("cast.tk") as tk, \
                    patch("cast.request", return_value=False) as send:
                root = Mock()
                root.winfo_screenwidth.return_value = w
                root.winfo_screenheight.return_value = h
                cast.Cast(root)
                root.title.assert_called_once_with("Aurora Cast")
                size = root.geometry.call_args.args[0].split("x")
                self.assertLess(int(size[0]), w)
                self.assertLess(int(size[1]), h)
                send.assert_not_called()
                self.assertEqual(len(tk.Button.call_args_list), 2)
                for btn, key in zip(tk.Button.call_args_list, (b"T", b"G")):
                    btn.kwargs["command"]()
                    send.assert_called_with(key)
                tk.Label.return_value.configure.assert_called_with(text="端末側で直接操作してください。")
