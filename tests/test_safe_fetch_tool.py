import unittest
from types import SimpleNamespace
from unittest.mock import patch

from skynet_runtime.safe_fetch_tool import SafeFetchTool


class SafeFetchToolTests(unittest.TestCase):
    def test_empty_allowlist_fails_closed(self):
        tool = SafeFetchTool(SimpleNamespace(fetch_allowed_hosts=frozenset()))
        with self.assertRaisesRegex(RuntimeError, "disabled"):
            tool.run("https://docs.example.org/")

    @patch("skynet_runtime.safe_fetch_tool.fetch_https")
    def test_tool_passes_only_configured_allowlist(self, fetch):
        fetch.return_value = {
            "status": 200,
            "final_url": "https://docs.example.org/guide",
            "content_type": "text/plain",
            "text": "safe content",
        }
        tool = SafeFetchTool(
            SimpleNamespace(fetch_allowed_hosts=frozenset({"docs.example.org"}))
        )
        result = tool.run("https://docs.example.org/guide")
        fetch.assert_called_once_with(
            "https://docs.example.org/guide", {"docs.example.org"}
        )
        self.assertIn("safe content", result)
        self.assertIn("HTTP 200", result)


if __name__ == "__main__":
    unittest.main()
