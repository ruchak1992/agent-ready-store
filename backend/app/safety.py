"""URL normalisation and SSRF guards.

The server fetches user-supplied hosts, so every hop (including redirects) must
resolve only to public IP addresses, use http(s) on the default ports, and we only
ever request a fixed set of paths on that host.
"""

from __future__ import annotations

import asyncio
import ipaddress
import re
import socket
from urllib.parse import urlsplit


class UnsafeURL(ValueError):
    """Input is not a public http(s) host we are willing to fetch."""


_HOST_RE = re.compile(r"^(?=.{1,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")


def normalise_domain(raw: str) -> str:
    """Accept 'brand.com', 'https://www.brand.com/products/x', etc. Return 'brand.com'.

    'www.' is dropped for the canonical id; fetching tries the bare host first and
    lets the store's own redirect take us to www if needed.
    """
    s = (raw or "").strip().lower()
    if not s:
        raise UnsafeURL("Enter a store URL, like brand.com")
    if "://" not in s:
        s = "https://" + s
    try:
        parts = urlsplit(s)
        port = parts.port
    except ValueError as e:
        raise UnsafeURL("That doesn't look like a valid store URL") from e
    if parts.scheme not in ("http", "https"):
        raise UnsafeURL("Only http(s) store URLs are supported")
    if parts.username or parts.password:
        raise UnsafeURL("URLs with credentials aren't supported")
    if port not in (None, 80, 443):
        raise UnsafeURL("Only standard web ports are supported")
    host = (parts.hostname or "").rstrip(".")
    try:
        host = host.encode("idna").decode("ascii")
    except UnicodeError as e:
        raise UnsafeURL("That doesn't look like a valid domain") from e
    if host.startswith("www."):
        host = host[4:]
    if not _HOST_RE.match(host):
        raise UnsafeURL("That doesn't look like a valid domain")
    if host.endswith((".local", ".internal", ".localhost", ".lan", ".home.arpa")):
        raise UnsafeURL("Private hostnames aren't allowed")
    return host


def _ip_is_public(ip: str) -> bool:
    addr = ipaddress.ip_address(ip)
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped:
        addr = addr.ipv4_mapped
    return addr.is_global and not addr.is_multicast


async def assert_public_host(host: str) -> None:
    """Resolve host and refuse if any address is private, loopback, link-local or reserved."""
    loop = asyncio.get_running_loop()
    try:
        infos = await loop.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except socket.gaierror as e:
        raise UnsafeURL(f"Couldn't find a website at {host}") from e
    ips = {info[4][0] for info in infos}
    if not ips:
        raise UnsafeURL(f"Couldn't find a website at {host}")
    for ip in ips:
        if not _ip_is_public(ip):
            raise UnsafeURL("That address isn't a public website")
