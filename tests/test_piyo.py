"""Offline tests for the pinned bundle and the one-file Android import."""
import hashlib
import io
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


class PiyoBand(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        source = Path(__file__).resolve().parents[1] / "desktop" / "piyo-band-player"
        self.launcher = self.home / source.name
        shutil.copyfile(source, self.launcher)
        home = patch.dict(os.environ, HOME=str(self.home))
        home.start()
        self.addCleanup(home.stop)

    def test_download_retry_and_offline_start(self):
        for arch in ("aarch64", "x86_64"):
            with patch("platform.machine", return_value=arch):
                app = runpy.run_path(str(self.launcher))
            data = arch.encode()
            app["HASHES"][arch] = hashlib.sha256(data).hexdigest()
            archive = self.home / app["NAME"]
            with patch("urllib.request.urlopen", return_value=io.BytesIO(b"broken")):
                with self.assertRaisesRegex(ValueError, "SHA-256"):
                    app["acquire"](True)
                self.assertFalse(archive.exists())
            with patch("urllib.request.urlopen", return_value=io.BytesIO(data)) as fetch:
                app["acquire"](True)
                fetch.assert_called_once_with(app["URL"], timeout=15)
                self.assertEqual(archive.read_bytes(), data)
            with patch("urllib.request.urlopen", side_effect=AssertionError("offline")):
                self.assertEqual(app["acquire"](), data)
            archive.write_bytes(b"damage")
            with patch("urllib.request.urlopen", return_value=io.BytesIO(data)):
                self.assertEqual(app["acquire"](), data)
            with patch("urllib.request.urlopen", side_effect=AssertionError("offline")):
                self.assertEqual(app["acquire"](), data)

    def test_import(self):
        midi = bytes.fromhex("4d546864 00000006 0000 0001 01e0 4d54726b 00000004 00ff2f00")
        def receive(name, data=midi):
            return subprocess.run([sys.executable, "-I", self.launcher, "--import", name],
                                  input=data, capture_output=True, timeout=5).returncode
        self.assertEqual(receive("試奏 1.MIDI"), 0)
        self.assertEqual(receive("試奏 1.MIDI"), 0)
        self.assertNotEqual(receive("../outside.mid"), 0)
        self.assertNotEqual(receive("x.mid", b"invalid"), 0)
        self.assertNotEqual(receive("x.exe"), 0)
        self.assertFalse((self.home / "outside.mid").exists())
        songs = self.home / "ミュージック"
        self.assertEqual({p.name: p.read_bytes() for p in songs.iterdir()},
                         {"試奏 1.MIDI": midi, "試奏 1 (1).MIDI": midi})
