"""Offline tests. No external model files, server, or Termux install required."""
import hashlib
import io
import os
from pathlib import Path
import ssl
import stat
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "compat"))
import aurora_model as model


class Response(io.BytesIO):
    def __init__(self, data=b"", status=200, **headers):
        super().__init__(data)
        self.status = status
        self.getheader = headers.get


class Installation(unittest.TestCase):
    data = b"GGUF" + bytes(range(112))

    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.target = root / "models" / "tiny.gguf"
        sha = hashlib.sha256(self.data).hexdigest()
        self.part = self.target.with_name(f".{sha}.part")
        self.enterContext(patch.multiple(model, MODEL=self.target, SIZE=len(self.data),
                                         BLOCK=16, SHA256=sha))
        self.tls = self.enterContext(patch.object(model, "HTTPSConnection"))
        self.requests = []
        self.responses = []
        def connect(host, *, timeout, context):
            self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
            self.assertTrue(context.check_hostname)
            self.assertTrue(timeout > 0)
            conn = Mock()
            self.requests.append((host, conn))
            conn.getresponse.side_effect = [self.responses.pop(0)]
            return conn
        self.tls.side_effect = connect
        self.progress = []
        self.event = lambda n, text: self.progress.append((n, text))

    def test_install_recheck_and_offline_status(self):
        self.assertFalse(model.ready())
        self.assertFalse(model.verify())
        self.tls.assert_not_called()
        self.responses.append(Response(self.data, **{"Content-Length": str(len(self.data))}))
        self.assertEqual(model.install(self.event), self.target)
        self.assertEqual(self.target.read_bytes(), self.data)
        self.assertEqual(stat.S_IMODE(self.target.stat().st_mode), 0o600)
        self.assertFalse(self.part.exists())
        self.assertTrue(model.ready())
        self.assertTrue(model.verify())
        self.assertEqual(self.progress[-1][0], 100)
        self.assertTrue(all(0 <= n <= 100 and message for n, message in self.progress))
        self.assertEqual(model.install(), self.target)
        self.assertEqual(self.tls.call_count, 1)
        self.assertIn(model.REVISION, self.requests[0][1].request.call_args.args[1])

    def test_interrupted_download_resumes_across_redirect(self):
        self.responses.append(Response(self.data[:48]))
        with self.assertRaisesRegex(model.ModelError, "途中"):
            model.install()
        self.assertFalse(self.target.exists())
        self.assertEqual(self.part.read_bytes(), self.data[:48])
        self.responses.extend([Response(status=302, Location="https://us.aws.cdn.hf.co/path?key=signed"),
                               Response(self.data[48:], 206, **{"Content-Range":"bytes 48-115/116"})])
        model.install()
        self.assertTrue(model.verify())
        for _, conn in self.requests[1:]:
            self.assertEqual(conn.request.call_args.kwargs["headers"]["Range"], "bytes=48-")
            conn.close.assert_called_once()
        self.assertEqual(self.requests[-1][1].request.call_args.args[1], "/path?key=signed")

    def test_ignored_range_restarts_or_verifies_complete_partial_offline(self):
        self.target.parent.mkdir()
        self.part.write_bytes(self.data[:30])
        self.responses.append(Response(self.data))
        model.install()
        self.assertTrue(model.verify())
        self.target.rename(self.part)
        self.assertEqual(model.install(), self.target)
        self.assertTrue(model.verify())
        self.assertEqual(self.tls.call_count, 1)

    def test_termux_recovers_verified_partial_without_network_or_copy(self):
        self.target.parent.mkdir()
        self.part.write_bytes(self.data)
        before = self.part.stat()
        termux = SimpleNamespace(**vars(os))
        for name in ("link", "pread"):
            vars(termux).pop(name, None)
        with patch.object(model, "os", termux), patch("shutil.disk_usage", return_value=Mock(free=0)):
            self.assertEqual(model.install(), self.target)
            self.assertTrue(model.verify())
        self.tls.assert_not_called()
        self.assertFalse(self.part.exists())
        self.assertTrue(os.path.samestat(before, self.target.stat()))

    def test_failed_move_is_retryable_without_downloading_again(self):
        self.responses.append(Response(self.data))
        with patch.object(model.subprocess, "run", return_value=Mock(returncode=1)):
            with self.assertRaises(model.ModelError):
                model.install()
        self.assertFalse(self.target.exists())
        self.assertEqual(self.part.read_bytes(), self.data)
        self.assertEqual(model.install(), self.target)
        self.assertEqual(self.tls.call_count, 1)

    def test_wrong_range_or_size_keeps_partial_and_does_not_publish(self):
        self.target.parent.mkdir()
        self.part.write_bytes(self.data[:10])
        for reply in [Response(self.data, 206, **{"Content-Range": "bytes 0-115/116"}),
                      Response(self.data, **{"Content-Length": "999"}),
                      Response(b"<!doctype html>"), Response(status=403)]:
            self.responses.append(reply)
            with self.assertRaises(model.ModelError):
                model.install()
            self.assertEqual(self.part.read_bytes(), self.data[:10])
            self.assertFalse(self.target.exists())

    def test_invalid_digest_never_published(self):
        self.responses.append(Response(self.data[:-1] + b"z"))
        with self.assertRaisesRegex(model.ModelError, "SHA-256"):
            model.install(self.event)
        self.assertFalse(self.target.exists())
        self.assertFalse(self.part.exists())
        self.assertLess(max(n for n, _ in self.progress), 100)

    def test_unsafe_redirects_and_network_errors_do_not_leak_urls(self):
        for dest in ("http://huggingface.co/x", "https://example.com", "https://evil.hf.co/",
                     "https://huggingface.co:444/", "https://abc@huggingface.co/",
                     "https://huggingface.co.example.com/"):
            self.responses.append(Response(status=302, Location=dest+"?token=SECRET"))
            with self.assertRaises(model.ModelError) as exc:
                model.install()
            self.assertNotIn("SECRET", str(exc.exception))
        self.responses.append(TimeoutError("SECRET"))
        with self.assertRaises(model.ModelError) as exc:
            model.install()
        self.assertNotIn("SECRET", str(exc.exception))

    def test_insufficient_space_and_non_regular_files(self):
        with patch("shutil.disk_usage", return_value=Mock(free=1)):
            with self.assertRaisesRegex(model.ModelError, "容量"):
                model.install()
        self.part.unlink(missing_ok=True)
        other = self.target.parent / "notes"
        other.write_text("original")
        for dest in (self.target, self.part):
            fixtures = [lambda: dest.symlink_to(other), lambda: os.mkfifo(dest)]
            if hasattr(os, "link"):
                fixtures.append(lambda: os.link(other, dest))
            for link in fixtures:
                link()
                with self.assertRaises(model.ModelError):
                    model.install()
                self.assertEqual(other.read_text(), "original")
                self.assertFalse(model.ready())
                dest.unlink()
        self.tls.assert_not_called()

    def test_model_corruption_does_not_overwrite_user_data(self):
        self.target.parent.mkdir()
        self.part.write_bytes(b"unrelated")
        with self.assertRaisesRegex(model.ModelError, "途中"):
            model.install()
        self.assertEqual(self.part.read_bytes(), b"unrelated")
        original = self.data[:-2] + b"xx"
        self.target.write_bytes(original)
        self.assertFalse(model.verify())
        with self.assertRaisesRegex(model.ModelError, "既存"):
            model.install()
        self.assertEqual(self.target.read_bytes(), original)
        self.tls.assert_not_called()

    def test_lock_and_late_destination(self):
        self.responses.append(Response(self.data))
        def compete(percent, message):
            if "検証中" in message:
                with self.assertRaisesRegex(model.ModelError, "別の画面"):
                    model.install()
                self.target.write_bytes(b"mine")
        with self.assertRaises(model.ModelError):
            model.install(compete)
        self.assertEqual(self.target.read_bytes(), b"mine")
        self.assertEqual(self.part.read_bytes(), self.data)
