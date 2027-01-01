"""Exercise the optional decoder without model downloads or a GPU."""
import hashlib
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "compat"))
import aurora_model
import aurora_taesd as tae


class DecoderTests(unittest.TestCase):
    payload = bytes(range(64))

    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.target = root / "models" / tae.MODEL.name
        self.enterContext(patch.object(tae, "MODEL", self.target))
        self.tls = self.enterContext(patch.object(aurora_model, "HTTPSConnection"))

    def fixture(self):
        self.enterContext(patch.multiple(tae, SIZE=len(self.payload), BLOCK=16,
                                         SHA256=hashlib.sha256(self.payload).hexdigest()))

    def response(self, data, status=200, **headers):
        body = io.BytesIO(data)
        body.status = status
        body.getheader = headers.get
        self.tls.return_value.getresponse.return_value = body

    def test_official_sd1_weights(self):
        self.assertEqual(tae.URL, "https://huggingface.co/madebyollin/taesd/resolve/"
                         "9565f9356505d7c3537d0e15c558520ed95142ee/diffusion_pytorch_model.safetensors")
        self.assertEqual(tae.SHA256, "db169d69145ec4ff064e49d99c95fa05d3eb04ee453de35824a6d0f325513549")
        self.assertEqual(tae.SIZE, 9_793_292)
        self.assertFalse(tae.ready())
        self.tls.assert_not_called()

    def test_setup_then_offline_reuse_and_tampering(self):
        self.fixture()
        self.response(self.payload)
        events = []
        self.assertEqual(tae.install(lambda n, text: events.append(n)), self.target)
        self.assertEqual(events[-1], 100)
        self.assertEqual(self.target.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.target.read_bytes(), self.payload)
        self.assertTrue(tae.verify())
        self.assertTrue(tae.ready())
        self.assertEqual(tae.install(), self.target)
        self.target.write_bytes(self.payload[::-1])
        self.assertFalse(tae.ready())
        with self.assertRaisesRegex(tae.ModelError, "既存"):
            tae.install()
        self.assertEqual(self.target.read_bytes(), self.payload[::-1])
        self.tls.assert_called_once()

    def test_bad_downloads_leave_no_files_or_signed_urls(self):
        self.fixture()
        for data in (self.payload[:-1], self.payload + b"!", self.payload[::-1]):
            self.response(data)
            with self.assertRaises(tae.ModelError):
                tae.install()
            self.assertFalse(any(self.target.parent.iterdir()))
        self.response(b"", 302, Location="http://example.com/?token=SECRET")
        with self.assertRaises(tae.ModelError) as error:
            tae.install()
        self.assertNotIn("SECRET", str(error.exception))
        self.assertFalse(any(self.target.parent.iterdir()))

    def test_symlinks_and_fifo_are_rejected_before_download(self):
        self.fixture()
        self.target.parent.mkdir()
        other = self.target.with_name("other")
        other.write_bytes(self.payload)
        for create in (lambda: self.target.symlink_to(other), lambda: os.mkfifo(self.target)):
            create()
            self.assertFalse(tae.verify())
            with self.assertRaises(tae.ModelError):
                tae.install()
            self.target.unlink()
        self.assertEqual(other.read_bytes(), self.payload)
        self.tls.assert_not_called()

    def test_concurrent_setup_and_late_destination(self):
        self.fixture()
        self.response(self.payload)

        def compete(n, message):
            if n == 99:
                with self.assertRaisesRegex(tae.ModelError, "別の画面"):
                    tae.install()
                self.target.write_bytes(b"mine")

        with self.assertRaises(tae.ModelError):
            tae.install(compete)
        self.assertEqual(self.target.read_bytes(), b"mine")
        self.assertEqual(list(self.target.parent.iterdir()), [self.target])
        self.tls.assert_called_once()
