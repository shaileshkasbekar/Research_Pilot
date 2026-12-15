"""SSRF protection for outbound page fetching.

Search results are untrusted: a malicious or poisoned result could point the
fetcher at an internal address (http://localhost:8000/..., a router admin page,
or a cloud metadata endpoint such as http://169.254.169.254/). Before every
request - including every redirect hop - we check that:

- the scheme is http or https,
- the URL carries no embedded credentials,
- the port is a normal web port,
- the host name resolves ONLY to public IP addresses.

Residual risk (documented): DNS could change between this check and the
connection ("DNS rebinding"). Fully closing that gap needs connection-level IP
pinning or an egress proxy; for this application the check above blocks the
practical attacks.
"""
import ipaddress
import socket
from urllib.parse import urlsplit

ALLOWED_SCHEMES = {"http", "https"}
ALLOWED_PORTS = {None, 80, 443, 8080, 8443}


class UnsafeURLError(ValueError):
    """The URL must not be fetched (non-public destination or unsupported form)."""


def _is_public_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
        or not ip.is_global
    )


def resolve_host(host: str) -> list[str]:
    infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    return sorted({info[4][0] for info in infos})


def assert_public_url(url: str, resolver=resolve_host) -> None:
    """Raise UnsafeURLError unless `url` is safe to fetch from the server."""
    parts = urlsplit(url)
    if parts.scheme.lower() not in ALLOWED_SCHEMES:
        raise UnsafeURLError(f"Unsupported URL scheme: {parts.scheme or 'none'}")
    if parts.username or parts.password:
        raise UnsafeURLError("URLs with embedded credentials are not fetched")
    host = (parts.hostname or "").strip().rstrip(".").lower()
    if not host:
        raise UnsafeURLError("URL has no host")
    try:
        port = parts.port
    except ValueError as exc:
        raise UnsafeURLError("Invalid port") from exc
    if port not in ALLOWED_PORTS:
        raise UnsafeURLError(f"Port {port} is not allowed")
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        raise UnsafeURLError("Local host names are not fetched")

    try:
        addresses = [ipaddress.ip_address(host)]  # the host is already an IP literal
    except ValueError:
        try:
            addresses = [ipaddress.ip_address(a.split("%")[0]) for a in resolver(host)]
        except OSError as exc:
            raise UnsafeURLError(f"Host could not be resolved: {host}") from exc
    if not addresses:
        raise UnsafeURLError(f"Host could not be resolved: {host}")
    bad = [str(a) for a in addresses if not _is_public_ip(a)]
    if bad:
        raise UnsafeURLError(f"Host {host} resolves to a non-public address ({', '.join(bad)})")
