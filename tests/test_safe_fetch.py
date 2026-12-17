import unittest
from unittest.mock import patch

from skynet_runtime.safe_fetch import SafeFetchError, fetch_https


class FakeResponse:
    def __init__(self, status=200, headers=None, body=b"ok"):
        self.status = status
        self.headers = headers or {"Content-Type": "text/plain"}
        self.body = body
        self.closed = False

    def getheader(self, name):
        return self.headers.get(name)

    def read(self, size=-1):
        if not self.body:
            return b""
        chunk, self.body = self.body[:size], self.body[size:]
        return chunk

    def close(self):
        self.closed = True


class FakeConnection:
    responses = []
    created = []

    def __init__(self, hostname, pinned_ip, timeout):
        self.hostname = hostname
        self.pinned_ip = pinned_ip
        self.timeout = timeout
        self.response = self.responses.pop(0)
        self.request_args = None
        self.closed = False
        self.created.append(self)

    def request(self, method, target, headers):
        self.request_args = (method, target, headers)

    def getresponse(self):
        return self.response

    def close(self):
        self.closed = True


class SafeFetchTests(unittest.TestCase):
    def setUp(self):
        FakeConnection.responses = []
        FakeConnection.created = []

    @patch("skynet_runtime.safe_fetch._PinnedHTTPSConnection", FakeConnection)
    @patch("skynet_runtime.safe_fetch.socket.getaddrinfo")
    def test_fetch_pins_public_ip_and_returns_bounded_text(self, getaddrinfo):
        getaddrinfo.return_value = [
            (2, 1, 6, "", ("93.184.216.34", 443))
        ]
        FakeConnection.responses = [FakeResponse(body=b"documentation")]
        result = fetch_https(
            "https://docs.example.org/guide?q=1",
            {"docs.example.org"},
            max_bytes=100,
        )
        self.assertEqual(result["text"], "documentation")
        self.assertEqual(FakeConnection.created[0].pinned_ip, "93.184.216.34")
        self.assertEqual(FakeConnection.created[0].request_args[1], "/guide?q=1")
        self.assertTrue(FakeConnection.created[0].closed)

    @patch("skynet_runtime.safe_fetch._PinnedHTTPSConnection", FakeConnection)
    @patch("skynet_runtime.safe_fetch.socket.getaddrinfo")
    def test_private_dns_answer_is_rejected_before_connect(self, getaddrinfo):
        getaddrinfo.return_value = [
            (2, 1, 6, "", ("127.0.0.1", 443))
        ]
        with self.assertRaisesRegex(SafeFetchError, "non-public"):
            fetch_https("https://docs.example.org/", {"docs.example.org"})
        self.assertEqual(FakeConnection.created, [])

    @patch("skynet_runtime.safe_fetch._PinnedHTTPSConnection", FakeConnection)
    @patch("skynet_runtime.safe_fetch.socket.getaddrinfo")
    def test_redirect_to_unlisted_host_is_rejected(self, getaddrinfo):
        getaddrinfo.return_value = [
            (2, 1, 6, "", ("93.184.216.34", 443))
        ]
        FakeConnection.responses = [
            FakeResponse(status=302, headers={"Location": "https://evil.example/"}),
        ]
        with self.assertRaisesRegex(SafeFetchError, "allowlist"):
            fetch_https("https://docs.example.org/", {"docs.example.org"})
        self.assertEqual(len(FakeConnection.created), 1)

    @patch("skynet_runtime.safe_fetch._PinnedHTTPSConnection", FakeConnection)
    @patch("skynet_runtime.safe_fetch.socket.getaddrinfo")
    def test_each_allowed_redirect_hop_is_resolved_again(self, getaddrinfo):
        getaddrinfo.side_effect = [
            [(2, 1, 6, "", ("93.184.216.34", 443))],
            [(2, 1, 6, "", ("1.1.1.1", 443))],
        ]
        FakeConnection.responses = [
            FakeResponse(status=301, headers={"Location": "https://cdn.example.org/final"}),
            FakeResponse(body=b"final"),
        ]
        result = fetch_https(
            "https://docs.example.org/start",
            {"docs.example.org", "cdn.example.org"},
        )
        self.assertEqual(result["final_url"], "https://cdn.example.org/final")
        self.assertEqual(getaddrinfo.call_count, 2)
        self.assertEqual(FakeConnection.created[1].pinned_ip, "1.1.1.1")

    @patch("skynet_runtime.safe_fetch._PinnedHTTPSConnection", FakeConnection)
    @patch("skynet_runtime.safe_fetch.socket.getaddrinfo")
    def test_declared_oversized_response_is_rejected(self, getaddrinfo):
        getaddrinfo.return_value = [
            (2, 1, 6, "", ("93.184.216.34", 443))
        ]
        FakeConnection.responses = [
            FakeResponse(headers={"Content-Length": "1000"}, body=b"")
        ]
        with self.assertRaisesRegex(SafeFetchError, "size limit"):
            fetch_https(
                "https://docs.example.org/",
                {"docs.example.org"},
                max_bytes=10,
            )


if __name__ == "__main__":
    unittest.main()
