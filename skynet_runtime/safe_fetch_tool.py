"""Small, explicit runtime tool wrapper around the hardened HTTPS fetch primitive."""
from .safe_fetch import fetch_https


class SafeFetchTool:
    def __init__(self, settings):
        self.allowed_hosts = settings.fetch_allowed_hosts

    def run(self, url):
        if not self.allowed_hosts:
            raise RuntimeError("Safe fetch is disabled: SKYNET_FETCH_ALLOWED_HOSTS is empty.")
        result = fetch_https(url, set(self.allowed_hosts))
        return (
            f"HTTP {result['status']}\n"
            f"URL: {result['final_url']}\n"
            f"Content-Type: {result.get('content_type') or 'unknown'}\n\n"
            f"{result['text']}"
        )
