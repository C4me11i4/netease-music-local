"""Network policy regression using only fake DNS, sockets, and HTTP byte strings."""
import io
import ipaddress
import socket
import ssl
import unittest
import urllib.request
from unittest.mock import MagicMock, patch
from netease_mcp import image_safety


URL = "https://fixture.invalid/calibration"


def address(ip):
    ip = ipaddress.ip_address(ip)
    family = socket.AF_INET if ip.version == 4 else socket.AF_INET6
    target = (str(ip), 443) if ip.version == 4 else (str(ip), 443, 0, 0)
    return family, socket.SOCK_STREAM, 6, "", target


def response(location=None):
    raw = MagicMock()
    if location is None:
        body = b"HTTP/1.1 200 OK\r\nContent-Type: image/png\r\nContent-Length: 3\r\nConnection: close\r\n\r\nabc"
    else:
        body = f"HTTP/1.1 302 Found\r\nLocation: {location}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n".encode()
    raw.makefile.return_value = io.BytesIO(body)
    return raw


class PinnedImageTransportTests(unittest.TestCase):
    def start(self, target, attribute, **kwargs):
        mock = patch.object(target, attribute, **kwargs)
        value = mock.start()
        self.addCleanup(mock.stop)
        return value

    def setUp(self):
        # No branch can open a real socket or contact a DNS resolver.
        self.dns = self.start(socket, "getaddrinfo")
        self.sockets = self.start(socket, "socket")
        self.tls = self.start(ssl.SSLContext, "wrap_socket", autospec=True)
        self.proxies = self.start(urllib.request, "getproxies", return_value={})

    def fake(self, answers, responses):
        self.dns.side_effect = answers
        self.sockets.side_effect = responses
        self.tls.side_effect = lambda context, raw, **kwargs: raw

    def fetch(self, url=URL):
        return image_safety.download_file_reference({"download_url":url}, 512)

    def test_dns_rebinding_does_not_create_second_resolution(self):
        raw=response()
        self.fake([[address("8.8.8.8")],[address("127.0.0.1")]], [raw])
        self.assertEqual(self.fetch(), b"abc")
        self.assertEqual(self.dns.call_count, 1)
        raw.connect.assert_called_once_with(("8.8.8.8",443))
        context, sock = self.tls.call_args.args
        self.assertIs(raw, sock)
        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode,ssl.CERT_REQUIRED)
        self.assertEqual(self.tls.call_args.kwargs["server_hostname"],"fixture.invalid")
        sent = b"".join(call.args[0] for call in raw.sendall.call_args_list)
        self.assertIn(b"Host: fixture.invalid\r\n", sent)

    def test_mixed_public_and_unsafe_addresses_never_connect(self):
        for ip in ("127.0.0.1","10.0.0.5","169.254.1.1","224.0.0.1",
                   "::1","::ffff:127.0.0.1","ff02::1","0.0.0.0"):
            with self.subTest(ip=ip):
                self.dns.side_effect = [[address("8.8.8.8"),address(ip)]]
                with self.assertRaisesRegex(ValueError,"non-public"):
                    self.fetch()
                self.sockets.assert_not_called()
                self.tls.assert_not_called()

    def test_redirect_resolves_each_new_hop_but_pins_actual_connections(self):
        first,second = response("https://fixture-two.invalid/next"),response()
        self.fake([[address("8.8.8.8")],[address("1.1.1.1")]], [first,second])
        self.assertEqual(self.fetch(), b"abc")
        self.assertEqual(self.dns.call_count,2)
        first.connect.assert_called_once_with(("8.8.8.8",443))
        second.connect.assert_called_once_with(("1.1.1.1",443))
        self.assertEqual([v.kwargs["server_hostname"] for v in self.tls.call_args_list],
                         ["fixture.invalid","fixture-two.invalid"])

    def test_redirect_to_unsafe_dns_result_never_connects(self):
        first=response("https://private.invalid/next")
        self.fake([[address("8.8.8.8")],[address("192.168.1.1")]], [first])
        with self.assertRaisesRegex(ValueError,"non-public"):
            self.fetch()
        self.assertEqual(self.sockets.call_count,1)
        self.assertEqual(self.tls.call_count,1)

    def test_invalid_scheme_port_credentials_and_raw_host_are_rejected(self):
        for url in ("http://fixture.invalid/a", "https://fixture.invalid:0/a",
                    "https://fixture.invalid:444/a", "https://@fixture.invalid/a",
                    "https://fixture%2einvalid/a", "https://fixture.invalid/a\nb"):
            with self.subTest(url=url):
                self.dns.reset_mock()
                with self.assertRaises(ValueError):
                    self.fetch(url)
                self.dns.assert_not_called()
                self.sockets.assert_not_called()

    def test_environment_proxy_cannot_replace_pinned_origin(self):
        raw=response()
        self.fake([[address("8.8.8.8")]], [raw])
        self.proxies.return_value={"https":"http://proxy.invalid:8080"}
        self.assertEqual(self.fetch(),b"abc")
        raw.connect.assert_called_once_with(("8.8.8.8",443))
        self.assertEqual(self.dns.call_count,1)

    def test_tls_failure_never_returns_data_and_closes_transport(self):
        raw=response()
        self.fake([[address("8.8.8.8")]], [raw])
        self.tls.side_effect=ssl.SSLCertVerificationError("mock certificate rejection")
        with self.assertRaisesRegex(ValueError,"could not be reached"):
            self.fetch()
        raw.close.assert_called()
        self.assertEqual(self.dns.call_count,1)

    def test_ipv6_keeps_validated_numeric_sockaddr(self):
        raw=response()
        self.fake([[address("2606:4700:4700::1111")]], [raw])
        self.assertEqual(self.fetch(), b"abc")
        raw.connect.assert_called_once_with(("2606:4700:4700::1111",443,0,0))
        self.assertEqual(self.dns.call_count,1)

    def test_non_https_redirect_never_opens_another_socket(self):
        first=response("http://fixture-two.invalid/next")
        self.fake([[address("8.8.8.8")]], [first])
        with self.assertRaises(ValueError):
            self.fetch()
        self.assertEqual(self.dns.call_count,1)
        self.assertEqual(self.sockets.call_count,1)

    def test_connection_fallback_uses_only_addresses_from_original_answer(self):
        failed,successful = response(),response()
        failed.connect.side_effect = OSError("mock unreachable first address")
        self.fake([[address("8.8.8.8"),address("1.1.1.1")]], [failed,successful])
        self.assertEqual(self.fetch(),b"abc")
        self.assertEqual(self.dns.call_count,1)
        failed.connect.assert_called_once_with(("8.8.8.8",443))
        failed.close.assert_called()
        successful.connect.assert_called_once_with(("1.1.1.1",443))
        self.assertEqual(self.tls.call_count,1)
