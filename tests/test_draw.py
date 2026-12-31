"""Offline tests for native image generation and its private desktop preview."""
from datetime import datetime
import hashlib
import os
from pathlib import Path
import stat
import struct
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "compat"), str(ROOT / "desktop")]
import aurora_draw as draw
from draw_client import DrawClient


def png_fixture():
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    header = struct.pack(">IIBBBBB", 512, 512, 8, 0, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(bytes(513 * 512))) + chunk(b"IEND", b""))


STUB = r'''
import hashlib, os, stat, sys, time
from pathlib import Path

home = Path.home()
def value(key):
    return sys.argv[sys.argv.index(key) + 1]

assert os.environ.get("HF_HUB_OFFLINE") == "1"
assert not any(key in os.environ for key in ("HF_TOKEN", "HTTP_PROXY", "AURORA_DRAW"))
assert stat.S_IMODE(Path.cwd().stat().st_mode) == 0o700
assert value("--backend") == "cpu" and value("--sampling-method") == "lcm"
assert value("-W") == value("-H") == "512" and value("--steps") == "4"
assert "--disable-image-metadata" in sys.argv and value("--cfg-scale") == "1"
assert Path(value("-m")) == home / "tiny checkpoint.gguf"
prompt = Path(value("--prompt-file")).read_bytes()
assert "PRIVATE" not in str(sys.argv)
assert sys.argv.count("-o") == sys.argv.count("--seed") == 1
out = Path(value("-o"))
assert out == Path("image.png")
(home / "digest").write_text(hashlib.sha256(prompt).hexdigest())
mode = (home / "mode").read_text()
if mode == "hold":
    (home / "pid").write_text(str(os.getpid()))
    time.sleep(20)
if mode == "fail":
    print("PRIVATE", file=sys.stderr)
    sys.exit(4)
if mode == "link":
    out.symlink_to(home / "fixture")
else:
    out.write_bytes((home / "fixture").read_bytes())
'''


class DrawTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, HOME=str(self.home), PREFIX=str(self.home / "usr"),
                                     AURORA_DRAW=str(self.home), HF_TOKEN="unexpected",
                                     HTTP_PROXY="http://127.0.0.1:1"))
        data = b"GGUF-test"
        self.model = self.home / "tiny checkpoint.gguf"
        self.model.write_bytes(data)
        self.enterContext(patch.multiple(draw.model, MODEL=self.model, SIZE=len(data),
                                         SHA256=hashlib.sha256(data).hexdigest()))
        install = self.enterContext(patch.object(draw.model, "install", side_effect=AssertionError))
        self.addCleanup(install.assert_not_called)
        self.fixture = self.home / "fixture"
        self.fixture.write_bytes(png_fixture())
        self.mode = self.home / "mode"
        self.mode.write_text("ok")
        self.engine = draw.engine()
        self.engine.parent.mkdir(parents=True)
        self.engine.write_text("#!" + sys.executable + "\n" + STUB)
        self.engine.chmod(0o700)
        request, reply = self.home / "draw-in", self.home / "draw-out"
        for fifo in (request, reply):
            os.mkfifo(fifo, 0o600)
        self.reader = os.open(request, os.O_RDONLY | os.O_NONBLOCK)
        self.addCleanup(os.close, self.reader)
        self.client = DrawClient()
        self.addCleanup(self.client.close)
        self.session = draw.DrawSession(self.home)
        self.bridge = draw.PromptBridge(reply, self.session, draw.status, draw.LIMIT)
        self.addCleanup(self.bridge.disconnect)

    def command(self, action, text=""):
        self.assertTrue(self.client.send(action, text))
        frame = os.read(self.reader, 4096)
        self.assertEqual(frame.count(b"\n"), 1)
        self.bridge.command(frame.rstrip(b"\n"))

    def result(self, status):
        self.bridge.thread.join(timeout=5)
        self.assertFalse(self.bridge.thread.is_alive())
        events = self.client.poll()
        self.assertEqual(events[-1]["status"], status, events[-1].get("message"))
        self.assertFalse(list((self.home / ".local/state/aurora").glob("draw-*")))
        return events[-1]

    def ready(self):
        self.command("status")
        self.assertEqual(self.client.poll()[0]["status"], "ready")

    def render(self, prompt="mountain lake"):
        return self.session.reply(prompt, lambda event: None, threading.Event(), seed=42)

    def test_missing_and_invalid_requests_do_not_install_or_run(self):
        self.model.unlink()
        self.command("status")
        event, = self.client.poll()
        self.assertEqual(event["status"], "missing")
        self.assertIn("aurora draw setup", event["message"])
        self.command("ask", "lake")
        self.result("missing")
        self.assertFalse(self.client.send("setup"))
        self.assertFalse(self.client.send("ask", "字" * 401))
        self.assertFalse(self.client.send("ask", "a\0b"))
        self.model.write_bytes(b"GGUF-test")
        self.ready()
        for prompt in ("  ", "<lora:other:1>", "字" * 401, "bad\0prompt"):
            self.assertEqual(self.render(prompt)["status"], "error")
        self.engine.unlink()
        self.assertEqual(draw.status()["status"], "missing")
        self.assertFalse((self.home / "digest").exists())
        self.assertFalse(draw.pictures().exists())

    def test_prompt_is_data_and_preview_is_private(self):
        self.ready()
        text = 'PRIVATE "lake"\n$(touch "$HOME/injected") ; --seed 2 -o other.png'
        self.command("ask", text)
        event = self.result("done")
        self.assertEqual((self.home / "digest").read_text(), hashlib.sha256(text.encode()).hexdigest())
        self.assertFalse((self.home / "injected").exists())
        self.assertNotIn("PRIVATE", str(event))
        self.assertEqual(event["png"], self.fixture.read_bytes())
        saved = draw.pictures() / event["filename"]
        for path in (saved, self.session.preview):
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            self.assertEqual(path.read_bytes(), event["png"])
        self.assertEqual(stat.S_IMODE(draw.pictures().stat().st_mode), 0o700)
        with self.assertRaises(ValueError):
            self.client.preview(dict(event, filename="../fixture"))
        self.session.preview.write_bytes(b"wrong")
        with self.assertRaises(ValueError):
            self.client.preview(event)
        self.session.preview.unlink()
        self.session.preview.symlink_to(saved)
        with self.assertRaises(OSError):
            self.client.preview(event)
        self.command("close")
        self.assertFalse(self.session.preview.is_symlink())
        self.assertEqual(saved.read_bytes(), event["png"])

    def test_cancel_reaps_process_and_releases_generation_lock(self):
        self.ready()
        self.mode.write_text("hold")
        self.command("ask", "lake")
        marker = self.home / "pid"
        deadline = time.monotonic() + 4
        while not marker.exists() and time.monotonic() < deadline:
            time.sleep(.02)
        self.assertTrue(marker.exists())
        self.assertEqual(self.render()["status"], "error")
        self.command("cancel")
        self.result("cancelled")
        with self.assertRaises(ProcessLookupError):
            os.kill(int(marker.read_text()), 0)
        self.assertFalse(self.session.preview.exists())
        self.assertFalse(list(draw.pictures().iterdir()))
        self.mode.write_text("ok")
        self.command("ask", "new landscape")
        self.result("done")
        self.assertEqual(len(list(draw.pictures().iterdir())), 1)

    def test_collision_does_not_replace_an_existing_picture(self):
        with patch.object(draw, "datetime") as clock, patch.object(draw.secrets, "token_hex", return_value="abc12345"):
            clock.now.return_value = datetime(2027, 1, 1)
            result = self.render()
            self.assertEqual(result["status"], "done")
            self.assertEqual(result["seed"], 42)
            saved = draw.pictures() / result["filename"]
            saved.write_bytes(b"existing")
            self.assertEqual(self.render()["status"], "error")
            self.assertEqual(saved.read_bytes(), b"existing")

    def test_does_not_follow_pictures_symlink_or_publish_interrupted_save(self):
        target = self.home / "elsewhere"
        target.mkdir()
        pictures = self.home / "Pictures"
        pictures.symlink_to(target)
        self.assertEqual(self.render()["status"], "error")
        self.assertFalse(list(target.iterdir()))
        pictures.unlink()
        with patch.object(draw.os, "fsync", side_effect=OSError):
            self.assertEqual(self.render()["status"], "error")
        self.assertFalse(self.session.preview.exists())
        self.assertFalse(list(draw.pictures().iterdir()))

    def test_timeout_failure_and_invalid_files_publish_nothing(self):
        self.mode.write_text("hold")
        with patch.object(draw, "TIMEOUT", 0):
            self.assertEqual(self.render()["status"], "error")
        for mode in ("link", "fail"):
            self.mode.write_text(mode)
            result = self.render("PRIVATE")
            self.assertEqual(result["status"], "error")
            self.assertNotIn("PRIVATE", result["message"])
        self.mode.write_text("ok")
        image = self.fixture.read_bytes()
        wrong_width = image[:16] + struct.pack(">I", 256) + image[20:]
        for data in (image[:-1], wrong_width, image + bytes(draw.MAX_IMAGE)):
            self.fixture.write_bytes(data)
            self.assertEqual(self.render()["status"], "error")
        self.assertFalse(self.session.preview.exists())
        self.assertFalse(list(draw.pictures().iterdir()))
