"""The drawing and chat models must coexist without cross-loading or HTTP retries."""
import hashlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "compat"))
import aurora_model as qwen
import aurora_sd_model as sd


class ImageModel(unittest.TestCase):
    payload = b"GGUF" + bytes(range(60))

    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.target = root / "models" / sd.MODEL.name
        self.target.parent.mkdir()
        self.enterContext(patch.object(sd, "MODEL", self.target))
        self.enterContext(patch.object(qwen, "MODEL", self.target.with_name(qwen.MODEL.name)))
        self.tls = self.enterContext(patch.object(qwen, "HTTPSConnection"))

    def tiny_model(self):
        digest = hashlib.sha256(self.payload).hexdigest()
        self.enterContext(patch.multiple(sd, SHA256=digest, SIZE=len(self.payload)))
        return self.target.with_name(f".{digest}.part")

    def test_pinned_artifact_and_space_check(self):
        self.assertEqual(sd.SIZE, 1_763_576_096)
        self.assertEqual(sd.SHA256, "fce8a6203550cd353089cd1615aa79f8cce5763862618106a6dff7fdbf002636")
        self.assertEqual(sd.URL, "https://huggingface.co/mzwing/Hassaku-LCM-GGUF/resolve/"
                         "dee21bae6ec0886f18244e9562e74a17a8d03bf5/hassakuHentaiModel_v13-LCM.q8_0.gguf")
        self.assertFalse(sd.ready())
        self.assertFalse(sd.verify())
        with patch("shutil.disk_usage", return_value=Mock(free=1_700_000_000)):
            with self.assertRaisesRegex(sd.ModelError, "1.9 GB"):
                sd.install()
        self.tls.assert_not_called()

    def test_hassaku_resume_leaves_existing_chat_and_download_untouched(self):
        part = self.tiny_model()
        part.write_bytes(self.payload[:16])
        chat_part = self.target.with_name(f".{qwen.SHA256}.part")
        chat_part.write_bytes(b"chat partial")
        qwen.MODEL.write_bytes(b"chat model")
        reply = io.BytesIO(self.payload[16:])
        reply.status = 206
        reply.getheader = {"Content-Range": "bytes 16-63/64"}.get
        conn = self.tls.return_value
        conn.getresponse.return_value = reply
        events = []
        self.assertEqual(sd.install(lambda n, msg: events.append((n, msg))), self.target)
        self.assertTrue(sd.ready())
        self.assertTrue(sd.verify())
        self.assertEqual(events[-1][0], 100)
        self.assertIn("Hassaku", events[-1][1])
        self.assertTrue(all("Qwen" not in message for _, message in events))
        self.assertIn(sd.REVISION, conn.request.call_args.args[1])
        self.assertEqual(conn.request.call_args.kwargs["headers"]["Range"], "bytes=16-")
        self.assertFalse(part.exists())
        self.assertEqual(self.target.read_bytes(), self.payload)
        self.assertEqual(qwen.MODEL.read_bytes(), b"chat model")
        self.assertEqual(chat_part.read_bytes(), b"chat partial")
        self.assertEqual(sd.install(), self.target)
        self.tls.assert_called_once()

    def test_offline_retry_after_failed_move_then_full_integrity_check(self):
        part = self.tiny_model()
        part.write_bytes(self.payload)
        with patch.object(qwen.subprocess, "run", return_value=Mock(returncode=1)):
            with self.assertRaisesRegex(sd.ModelError, "aurora draw setup"):
                sd.install()
        self.assertEqual(part.read_bytes(), self.payload)
        self.assertEqual(sd.install(), self.target)
        self.target.write_bytes(self.payload[:-1] + b"!")
        self.assertFalse(sd.verify())
        with self.assertRaisesRegex(sd.ModelError, "既存"):
            sd.install()
        self.tls.assert_not_called()

    def test_corrupt_pending_image_is_never_published(self):
        part = self.tiny_model()
        part.write_bytes(self.payload[:-1] + b"!")
        with self.assertRaisesRegex(sd.ModelError, "SHA-256"):
            sd.install()
        self.assertFalse(sd.ready())
        self.assertFalse(self.target.exists())
        self.assertFalse(part.exists())
        self.tls.assert_not_called()
