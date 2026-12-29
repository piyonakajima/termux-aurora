"""Offline checks of the on-demand Debian connectivity diagnostic."""
import http.client
import io
from pathlib import Path
import socket
import ssl
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))
import netcheck


class NetworkTests(unittest.TestCase):
    def setUp(self):
        self.connection = self.enterContext(patch("netcheck.http.client.HTTPSConnection"))
        self.conn = self.connection.return_value
        self.response = self.conn.getresponse.return_value.__enter__.return_value
        self.response.status = 200
        self.package = self.enterContext(patch("netcheck.subprocess.check_output", return_value="140.2.0esr-1"))
        self.out = self.enterContext(patch("sys.stdout", new=io.StringIO()))

    def test_only_two_fixed_targets_and_verified_head_requests(self):
        self.response.status = 302
        self.assertEqual(netcheck.main(), 0)
        self.assertEqual([c.args[0] for c in self.connection.call_args_list],
                         ["www.youtube.com", "www.wikipedia.org"])
        for c in self.connection.call_args_list:
            ctx = c.kwargs["context"]
            self.assertTrue(ctx.check_hostname)
            self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
            self.assertLessEqual(c.kwargs["timeout"], 5)
        self.assertEqual(self.conn.request.call_count, 2)
        for c in self.conn.request.call_args_list:
            self.assertEqual((c.args, c.kwargs), (("HEAD", "/"), {}))
        self.response.read.assert_not_called()
        self.assertEqual(self.conn.close.call_count, 2)
        self.assertIn("転送先は未確認", self.out.getvalue())
        self.assertIn("動画再生はこの検査の対象外", self.out.getvalue())

    def test_http_limitations(self):
        for status, text in [(403, "拒否"), (429, "利用制限"), (503, "503")]:
            self.response.status = status
            ok, message = netcheck.check(netcheck.SITES[0])
            self.assertFalse(ok)
            self.assertIn("応答あり", message)
            self.assertIn(text, message)

    def test_failure_categories_and_no_raw_details(self):
        for error, text in [(socket.gaierror, "DNS"), (ssl.SSLCertVerificationError, "証明書"),
                            (ssl.SSLError, "TLS"), (TimeoutError, "時間切れ"),
                            (http.client.BadStatusLine, "HTTPS"), (ConnectionError, "HTTPS")]:
            with self.subTest(error=error):
                self.conn.request.side_effect = error("private")
                ok, message = netcheck.check(netcheck.SITES[0])
                self.assertFalse(ok)
                self.assertIn(text, message)
                self.assertNotIn("private", message)
        self.assertEqual(self.conn.close.call_count, 6)

    def test_both_sites_attempted_on_failure(self):
        self.package.side_effect = FileNotFoundError("private")
        self.conn.request.side_effect = [TimeoutError("private"), None]
        self.assertEqual(netcheck.main(), 1)
        result = self.out.getvalue()
        self.assertIn("www.youtube.com NG", result)
        self.assertIn("www.wikipedia.org OK", result)
        self.assertNotIn("private", result)


if __name__ == "__main__":
    unittest.main()
