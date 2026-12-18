"""Small, explicit runtime tool wrapper around the hardened HTTPS fetch primitive."""
from urllib.parse import urlsplit

from .safe_fetch import SafeFetchError, fetch_https

MAX_FETCH_URL_CHARS = 2048


class SafeFetchTool:
    def __init__(self, settings):
        self.allowed_hosts = frozenset(settings.fetch_allowed_hosts)

    def validate_request(self, url):
        if not self.allowed_hosts:
            raise SafeFetchError("Safe fetch is disabled: SKYNET_FETCH_ALLOWED_HOSTS is empty.")
        if not isinstance(url, str) or not url or len(url) > MAX_FETCH_URL_CHARS:
            raise SafeFetchError("URL must be a non-empty string of at most 2048 characters.")
        parsed = urlsplit(url)
        if parsed.scheme.lower() != "https" or not parsed.hostname:
            raise SafeFetchError("Only HTTPS URLs with a hostname are allowed.")
        if parsed.username is not None or parsed.password is not None:
            raise SafeFetchError("URL credentials are not allowed.")
        try:
            port = parsed.port
            host = parsed.hostname.encode("idna").decode("ascii").lower().rstrip(".")
        except (ValueError, UnicodeError) as exc:
            raise SafeFetchError("Invalid URL hostname or port.") from exc
        if port not in (None, 443):
            raise SafeFetchError("Only the standard HTTPS port is allowed.")
        if host not in self.allowed_hosts:
            raise SafeFetchError("URL host is not on the HTTPS fetch allowlist.")
        return host

    def run(self, url):
        try:
            self.validate_request(url)
        except SafeFetchError as exc:
            raise RuntimeError(str(exc)) from exc
        result = fetch_https(url, set(self.allowed_hosts))
        return (
            f"HTTP {result['status']}\\n"
            f"URL: {result['final_url']}\\n"
            f"Content-Type: {result.get('content_type') or 'unknown'}\\n\\n"
            f"{result['text']}"
        )
