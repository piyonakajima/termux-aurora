"""Loopback-only TLS integration with a fake device and no Android GPU."""
from contextlib import contextmanager, redirect_stdout
from io import StringIO
import os
from pathlib import Path
import socket
import ssl
import stat
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "compat"))
import aurora_lan as lan


class Addresses(unittest.TestCase):
    def test_requires_literal_private_ipv4(self):
        for value in ("10.0.0.1", "172.16.2.3", "172.31.254.20", "192.168.9.123"):
            self.assertEqual(lan.private_ip(value), value)
        for value in ("", "192.168.1.1:80", "192.168.1.1\n", "::1", "127.0.0.1",
                      "169.254.3.1", "0.0.0.0", "100.64.0.3", "172.32.0.1", "172.15.2.3",
                      "8.8.8.8", "host.local", "192.168.1.3/16", 167772161, None):
            with self.subTest(value=value), self.assertRaises(lan.LanError):
                lan.private_ip(value)


class Transport(unittest.TestCase):
    IP = "127.0.0.1"
    INFO = dict(model="テスト端末", gpu="Test GPU", vendor="Simulator", gl="OpenGL ES 3.2")

    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(lan, "STATE", folder))
        self.tls = lan._server_context()
        # Actual TLS and sockets with loopback allowed only within these tests.
        self.listener = self.enterContext(socket.socket())
        self.listener.bind((self.IP, 0))
        self.listener.listen(4)
        self.listener.settimeout(4)
        self.enterContext(patch.object(lan, "PORT", self.listener.getsockname()[1]))
        self.enterContext(patch.object(lan, "private_ip", return_value=self.IP))
        self.buffer = self.enterContext(redirect_stdout(StringIO()))
        r, w = os.pipe()
        self.enterContext(patch("sys.stdin", self.enterContext(os.fdopen(r))))
        self.input = self.enterContext(os.fdopen(w, "w", buffering=1))
        self.engine = Mock()
        self.engine.batch.return_value = "a" * 64
        fake = Mock()
        fake.BatchError = type("BatchError", (RuntimeError,), {})
        fake.Engine.side_effect = self.fake_engine
        self.enterContext(patch.dict(sys.modules, aurora_batch=fake))

    @contextmanager
    def fake_engine(self):
        try:
            yield self.engine
        finally:
            self.engine.close()

    @contextmanager
    def connection(self):
        errors = []

        def serve():
            try:
                client, address = self.listener.accept()
                with client, self.tls.wrap_socket(client, server_side=True) as tls:
                    lan._session(tls, address[0], self.INFO)
            except (lan.LanError, OSError):
                pass
            except Exception as exc:
                errors.append(exc)

        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
        try:
            yield
        finally:
            thread.join(timeout=3)
            self.assertFalse(thread.is_alive(), "Worker did not close the TLS session")
            if errors:
                raise errors[0]

    def approve(self, code):
        self.assertRegex(code, r"^\d{8}$")
        print(code, file=self.input)

    def register(self):
        with self.connection():
            peer = lan.pair(self.IP, self.approve)
        self.assertEqual(peer["id"], lan.local_worker_id())
        self.assertEqual(peer["model"], self.INFO["model"])
        self.assertEqual(peer["gpu"], self.INFO["gpu"])
        self.assertNotIn(peer["token"], self.buffer.getvalue())
        return peer

    def test_pair_persist_reconnect_and_batch(self):
        peer = self.register()
        for path in lan.STATE.iterdir():
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            self.assertNotIn(peer["token"].encode(), path.read_bytes())
        self.tls = lan._server_context()
        with self.connection(), lan.Remote(peer) as remote:
            self.assertEqual(remote.info, self.INFO)
            self.assertEqual(remote.prepare(), self.INFO)
            self.assertEqual(remote.batch(64, 32), "a" * 64)
            self.engine.batch.assert_called_once_with(64, 32)
        self.engine.close.assert_called_once()

    def test_tls12_pair_and_fresh_registration_revoke_old_token(self):
        self.tls.maximum_version = ssl.TLSVersion.TLSv1_2
        peer = self.register()
        next_peer = self.register()
        self.assertEqual(peer["id"], next_peer["id"])
        self.assertNotEqual(peer["token"], next_peer["token"])
        for invalid in (peer, dict(next_peer, pin="0"*64), dict(next_peer, id="1"*32)):
            with self.connection(), self.assertRaises(lan.LanError):
                with lan.Remote(invalid):
                    self.fail("Invalid worker accepted")
        self.engine.batch.assert_not_called()

    def test_mismatch_or_cancellation_never_register(self):
        with self.connection(), self.assertRaisesRegex(lan.LanError, "番号"):
            lan.pair(self.IP, lambda code: self.approve(f"{(int(code) + 1) % 100000000:08}"))
        with self.connection(), self.assertRaises(KeyboardInterrupt):
            lan.pair(self.IP, Mock(side_effect=KeyboardInterrupt))
        self.assertFalse((lan.STATE / "auth").exists())

    def test_reject_invalid_job_and_bad_result(self):
        peer = self.register()
        for job in (dict(start=-1, count=32), dict(start=True, count=32),
                    dict(start=0, count=32, arg="x"), dict(start=0, count=33)):
            with self.connection(), lan.Remote(peer) as remote:
                remote.prepare()
                lan._send(remote.sock, **job)
                with self.assertRaises(lan.LanError):
                    remote._reply(2)
        self.engine.batch.assert_not_called()
        self.engine.batch.return_value = "xyz"
        with self.connection(), lan.Remote(peer) as remote:
            remote.prepare()
            with self.assertRaises(lan.LanError):
                remote.batch(0, 32)

    def test_close_from_another_thread_releases_blocked_call(self):
        entered = threading.Event()
        release = threading.Event()
        errors = []

        def block(*_):
            entered.set()
            release.wait(3)
            return "1" * 64

        def compute():
            try:
                remote.batch(0, 32)
            except Exception as exc:
                errors.append(exc)

        self.engine.batch.side_effect = block
        peer = self.register()
        with self.connection(), lan.Remote(peer) as remote:
            remote.prepare()
            thread = threading.Thread(target=compute)
            thread.start()
            try:
                self.assertTrue(entered.wait(2))
                remote.close()
                thread.join(timeout=1)
                self.assertFalse(thread.is_alive())
                self.assertEqual(len(errors), 1)
                self.assertIsInstance(errors[0], lan.LanError)
            finally:
                release.set()
        self.engine.close.assert_called_once()

    def test_unknown_or_oversize_frame_is_closed(self):
        for frame in (b"{}\n", b"[]\n", b"invalid\n", b"a" * 4097,
                      b'{"op":"x","op":"pair-v1"}\n', b'{"op":"pair-v1"}\n{}\n'):
            with self.connection():
                client = lan.Remote(dict(ip=self.IP))
                try:
                    client._connect()
                    client.sock.sendall(frame)
                    with self.assertRaises((lan.LanError, OSError)):
                        client._reply(2)
                finally:
                    client.close()
        self.assertFalse((lan.STATE / "auth").exists())

    def test_reset_removes_auth_and_preserves_id(self):
        peer = self.register()
        with patch.object(lan, "_worker_info", return_value=self.INFO), \
                patch("socket.socket.accept", side_effect=KeyboardInterrupt), patch.object(lan, "PORT", 0):
            self.assertEqual(lan.worker(self.IP, reset=True), 0)
        self.assertEqual(lan.local_worker_id(), peer["id"])
        with self.connection(), self.assertRaisesRegex(lan.LanError, "登録"):
            with lan.Remote(peer):
                self.fail("Old token remained usable")
