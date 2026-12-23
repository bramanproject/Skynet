"""HTTPS fetch with host allowlisting, DNS pinning, and per-hop redirect checks."""
from __future__ import annotations

import hashlib
import http.client
import ipaddress
import socket
import ssl
import urllib.parse
import urllib.error


DEFAULT_MAX_BYTES = 500_000
DEFAULT_TIMEOUT = 20
DEFAULT_MAX_REDIRECTS = 3
_REDIRECT_CODES = {301, 302, 303, 307, 308}


class SafeFetchError(ValueError):
    pass


class ChallengeRequired(SafeFetchError):
    """Explicit provider challenge. A bare 403 is not evidence of one."""


def _canonical_host(host: str) -> str:
    if not host:
        raise SafeFetchError("URL hostname is required")
    try:
        return host.encode("idna").decode("ascii").lower().rstrip(".")
    except UnicodeError as exc:
        raise SafeFetchError("Invalid internationalized hostname") from exc


def _validate_url(url: str, allowed_hosts: set[str]) -> urllib.parse.SplitResult:
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme.lower() != "https":
        raise SafeFetchError("Only HTTPS URLs are allowed")
    if not parsed.hostname or parsed.username is not None or parsed.password is not None:
        raise SafeFetchError("URL must contain a hostname and no embedded credentials")
    try:
        port = parsed.port
    except ValueError as exc:
        raise SafeFetchError("Invalid URL port") from exc
    if port not in (None, 443):
        raise SafeFetchError("Only the standard HTTPS port is allowed")
    host = _canonical_host(parsed.hostname)
    allowed = {_canonical_host(item) for item in allowed_hosts}
    if host not in allowed:
        raise SafeFetchError("URL host is not on the HTTPS fetch allowlist")
    return parsed


def _resolve_public_ip(host: str) -> str:
    try:
        answers = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise SafeFetchError(f"Hostname resolution failed: {exc}") from exc
    if not answers:
        raise SafeFetchError("Hostname did not resolve")
    public = []
    for answer in answers:
        try:
            ip = ipaddress.ip_address(answer[4][0])
        except ValueError as exc:
            raise SafeFetchError("Resolver returned an invalid IP address") from exc
        # Reject the entire DNS answer set if any result is non-public. This
        # prevents selecting a public answer from a mixed public/private set.
        if not ip.is_global or ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved or ip.is_unspecified:
            raise SafeFetchError("Hostname resolves to a non-public or reserved IP address")
        public.append(str(ip))
    return public[0]


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """Connect to the already-validated IP while retaining TLS hostname checks."""

    def __init__(self, hostname: str, pinned_ip: str, timeout: int):
        super().__init__(hostname, port=443, timeout=timeout, context=ssl.create_default_context())
        self._pinned_ip = pinned_ip

    def connect(self):
        raw = socket.create_connection((self._pinned_ip, 443), self.timeout, self.source_address)
        try:
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
        except Exception:
            raw.close()
            raise


def fetch_https(
    url: str,
    allowed_hosts: set[str],
    max_bytes: int = DEFAULT_MAX_BYTES,
    timeout: int = DEFAULT_TIMEOUT,
    max_redirects: int = DEFAULT_MAX_REDIRECTS,
    *, public_source: bool = False, text_limit: int = 30000, include_bytes: bool = False,
) -> dict:
    """Fetch a public allowlisted HTTPS URL, validating and pinning every hop."""
    if max_bytes < 1 or timeout < 1 or max_redirects < 0:
        raise ValueError("Fetch limits must be positive (redirect count may be zero)")
    current_url = url
    redirects = 0
    while True:
        parsed = _validate_url(current_url, allowed_hosts)
        if public_source and (len(current_url) > 2048 or parsed.query or parsed.fragment
                              or any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in current_url)):
            raise SafeFetchError("Invalid public source redirect")
        host = _canonical_host(parsed.hostname)
        pinned_ip = _resolve_public_ip(host)
        target = urllib.parse.urlunsplit(("", "", parsed.path or "/", parsed.query, ""))
        connection = _PinnedHTTPSConnection(host, pinned_ip, timeout)
        try:
            connection.request(
                "GET",
                target,
                headers={"Host": host, "User-Agent": "SkynetResearchBot/0.4"},
            )
            response = connection.getresponse()
            if response.getheader("cf-mitigated") == "challenge":
                response.close()
                raise ChallengeRequired("Provider challenge required")
            if response.status in _REDIRECT_CODES:
                location = response.getheader("Location")
                response.close()
                if not location:
                    raise SafeFetchError("Redirect response did not include a Location header")
                if redirects >= max_redirects:
                    raise SafeFetchError("Redirect limit exceeded")
                if public_source and (len(location) > 2048 or any(
                        c.isspace() or ord(c) < 32 or ord(c) == 127 for c in location)):
                    raise SafeFetchError("Invalid public source redirect")
                current_url = urllib.parse.urljoin(current_url, location)
                redirects += 1
                continue

            content_length = response.getheader("Content-Length")
            if content_length is not None:
                try:
                    declared_size = int(content_length)
                except ValueError as exc:
                    raise SafeFetchError("Invalid Content-Length header") from exc
                if declared_size < 0 or declared_size > max_bytes:
                    raise SafeFetchError("Response exceeds the configured size limit")

            if response.status in (401, 403, 451):
                raise SafeFetchError("Public source access denied")
            if public_source and (response.status != 200 or
                                  response.getheader("Content-Encoding") not in (None, "identity")):
                raise SafeFetchError("Expected a complete, uncompressed public source")
            chunks = []
            total = 0
            while True:
                chunk = response.read(min(65536, max_bytes + 1 - total))
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise SafeFetchError("Response exceeds the configured size limit")
                chunks.append(chunk)
            if response.status < 200 or response.status >= 300:
                raise SafeFetchError(f"Upstream returned HTTP {response.status}")
            if public_source and content_length is not None and total != declared_size:
                raise SafeFetchError("Incomplete public source")
            raw = b"".join(chunks)
            return {
                **({"body": raw} if include_bytes and max_redirects==0 else {}),
                "status": response.status,
                "raw_sha256": hashlib.sha256(raw).hexdigest(),
                "content_type": response.getheader("Content-Type"),
                "final_url": current_url,
                "text": raw.decode("utf-8", errors="replace")[:min(200000, text_limit)],
            }
        except (OSError, http.client.HTTPException) as exc:
            raise SafeFetchError(f"HTTPS fetch failed: {exc}") from exc
        finally:
            connection.close()
