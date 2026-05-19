"""SSRF protection for user-provided URLs that the server will fetch.

The system scrapes any URL written into a niche. Without these checks, an attacker
could submit `http://169.254.169.254/...` (cloud metadata) or `http://10.0.0.5/...`
(internal services) and exfiltrate data via the markdown scraped output.

Validation runs at write time (POST/PUT) AND at resolution time (POST /sessions),
because policy may have tightened since the niche was saved.
"""
import asyncio
import ipaddress
import socket
from urllib.parse import urlparse

from automatizacion_content.config import get_settings

URL_MAX_LEN = 2048
EXTRACT_MAX_LEN = 500
ALLOWED_SCHEMES = {"https"}


class URLValidationError(Exception):
    """Raised when a URL fails an SSRF / policy check. Message is safe to surface to clients.

    Inherits from Exception (NOT ValueError) so that internal try/except ValueError blocks
    in this module — used to probe whether a string is a valid IP — don't accidentally
    swallow our own raised validation errors.
    """


def _allowlist() -> set[str] | None:
    raw = get_settings().niches_host_allowlist
    if not raw:
        return None
    return {h.strip().lower() for h in raw.split(",") if h.strip()}


def _is_blocked_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


async def _resolve(host: str) -> list[str]:
    """Resolve host to all IPs (A + AAAA). Returns string addresses."""
    loop = asyncio.get_running_loop()
    try:
        infos = await loop.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise URLValidationError(f"DNS resolution failed for {host}: {exc}") from exc
    seen: set[str] = set()
    for info in infos:
        # info = (family, type, proto, canonname, sockaddr)
        sockaddr = info[4]
        if sockaddr:
            seen.add(sockaddr[0])
    return list(seen)


async def validate_url(url: str) -> None:
    """Raise URLValidationError if `url` is unsafe to fetch server-side."""
    if not isinstance(url, str) or not url:
        raise URLValidationError("url must be a non-empty string")
    if len(url) > URL_MAX_LEN:
        raise URLValidationError(f"url exceeds {URL_MAX_LEN} chars")

    parsed = urlparse(url)
    if parsed.scheme.lower() not in ALLOWED_SCHEMES:
        raise URLValidationError(f"scheme '{parsed.scheme}' not allowed (only https)")

    host = (parsed.hostname or "").lower()
    if not host:
        raise URLValidationError("url has no host")

    # Reject raw IP literals — only named hosts may pass.
    try:
        ipaddress.ip_address(host)
        raise URLValidationError("ip literals not allowed; use a hostname")
    except ValueError:
        pass  # not an IP, good

    allow = _allowlist()
    if allow is not None and host not in allow:
        raise URLValidationError(f"host '{host}' not in NICHES_HOST_ALLOWLIST")

    # Resolve and check all returned IPs against the block list.
    ips = await _resolve(host)
    if not ips:
        raise URLValidationError(f"no IPs resolved for {host}")
    for ip_str in ips:
        try:
            ip = ipaddress.ip_address(ip_str.split("%")[0])  # strip IPv6 scope
        except ValueError:
            raise URLValidationError(f"unparseable IP '{ip_str}' for {host}") from None
        if _is_blocked_ip(ip):
            raise URLValidationError(
                f"host '{host}' resolves to disallowed IP {ip} "
                "(private/loopback/link-local/multicast/reserved)"
            )


async def validate_sources(sources: list[dict]) -> None:
    """Validate a list of {url, extract} sources. Raises on the first failure."""
    for i, src in enumerate(sources):
        url = src.get("url", "")
        extract = src.get("extract", "")
        try:
            await validate_url(url)
        except URLValidationError as exc:
            raise URLValidationError(f"sources[{i}].url: {exc}") from exc
        if not isinstance(extract, str):
            raise URLValidationError(f"sources[{i}].extract must be a string")
        if len(extract) > EXTRACT_MAX_LEN:
            raise URLValidationError(
                f"sources[{i}].extract exceeds {EXTRACT_MAX_LEN} chars"
            )
