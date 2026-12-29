"""Offline checks of the on-demand Debian connectivity diagnostic."""
import http.client
import io
from pathlib import Path
import socket
import ssl
import sys
import threading
import unittest
from unittest.mock import MagicMock, call, patch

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
        agent = "Termux-Aurora-NetCheck/1.0 (https://github.com/piyonakajima/termux-aurora)"
        for c in self.conn.request.call_args_list:
            self.assertEqual(c.args, ("HEAD", "/"))
            self.assertEqual(c.kwargs, {"headers": {"User-Agent": agent}})
        self.response.read.assert_not_called()
        self.assertEqual(self.conn.close.call_count, 2)
        self.assertIn("転送先は未確認", self.out.getvalue())
        self.assertIn("動画再生はこの検査の対象外", self.out.getvalue())
        self.assertNotIn("https://", self.out.getvalue())
        self.assertNotIn("Debian から YouTube", self.out.getvalue())

    def test_youtube_ok_wikipedia_forbidden_is_still_reachable(self):
        wiki = MagicMock()
        wiki.__enter__.return_value.status = 403
        self.conn.getresponse.side_effect = [self.conn.getresponse.return_value, wiki]
        self.assertEqual(netcheck.main(), 1)
        result = self.out.getvalue()
        self.assertIn("www.youtube.com OK HTTP 200", result)
        self.assertIn("www.wikipedia.org 応答あり HTTP 403", result)
        self.assertIn("検査用のリクエストを拒否", result)
        self.assertIn("両サイト", result)
        self.assertNotIn("NG", result)
        self.assertEqual(self.conn.request.call_count, 2)
        wiki.__enter__.return_value.read.assert_not_called()

    def test_http_limitations(self):
        for status, text in [(404, "検査用"), (429, "利用制限"), (503, "サーバー側")]:
            with self.subTest(status=status), patch("sys.stdout", new=io.StringIO()) as out:
                self.response.status = status
                self.assertEqual(netcheck.main(), 1)
                self.assertIn(f"応答あり HTTP {status}", out.getvalue())
                self.assertIn(text, out.getvalue())
                self.assertNotIn("NG", out.getvalue())

    def test_failure_categories_and_no_raw_details(self):
        for error, text in [(socket.gaierror, "DNS"), (ssl.SSLCertVerificationError, "証明書"),
                            (ssl.SSLError, "TLS"), (TimeoutError, "時間切れ"),
                            (http.client.BadStatusLine, "HTTPS"), (ConnectionError, "HTTPS")]:
            with self.subTest(error=error):
                self.conn.request.side_effect = error("private")
                status, message = netcheck.check(netcheck.SITES[0])
                self.assertIsNone(status)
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
        self.assertNotIn("両サイト", result)
        self.assertNotIn("private", result)

    def test_dns_only_fixed_hosts_without_http_or_addresses(self):
        with patch("netcheck.socket.getaddrinfo", return_value=["192.0.2.1"]) as lookup:
            self.assertEqual(netcheck.main(["--dns"]), 0)
        self.assertEqual(lookup.call_args_list, [
            call(host, None, type=socket.SOCK_STREAM)
            for host in ("www.youtube.com", "i.ytimg.com", "www.wikipedia.org")
        ])
        self.connection.assert_not_called()
        self.package.assert_not_called()
        result = self.out.getvalue()
        self.assertEqual(result.count("DNS OK"), 3)
        self.assertNotIn("192.0.2.1", result)
        self.assertIn("CDN", result)
        self.assertIn("Firefox での再生は確認していません", result)

    def test_dns_only_continues_after_errors_and_empty_answers(self):
        answers = [socket.gaierror("private"), [], ["192.0.2.1"]]
        with patch("netcheck.socket.getaddrinfo", side_effect=answers):
            self.assertEqual(netcheck.main(["--dns"]), 1)
        result = self.out.getvalue()
        self.assertIn("www.youtube.com DNS NG", result)
        self.assertIn("i.ytimg.com DNS NG", result)
        self.assertIn("www.wikipedia.org DNS OK", result)
        self.assertNotIn("private", result)
        self.connection.assert_not_called()

    def test_dns_only_timeout_does_not_wait_for_resolver(self):
        release = threading.Event()

        def delayed_response(*args, **kwargs):
            release.wait(timeout=2)
            return ["192.0.2.1"]

        self.assertEqual(netcheck.DNS_TIMEOUT, 5)
        try:
            with patch("netcheck.socket.getaddrinfo", side_effect=delayed_response), \
                    patch("netcheck.DNS_TIMEOUT", 0.05):
                self.assertFalse(netcheck.check_dns("www.youtube.com"))
        finally:
            release.set()

    def test_no_custom_dns_hosts(self):
        with patch("netcheck.socket.getaddrinfo") as lookup:
            for args in (["--dns", "example.com"], ["example.com"]):
                with self.assertRaises(SystemExit):
                    netcheck.main(args)
            lookup.assert_not_called()
        self.connection.assert_not_called()


if __name__ == "__main__":
    unittest.main()
