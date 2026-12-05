"""Fetch a caller-supplied media URL without following it into a private network."""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable
from urllib.parse import urljoin, urlsplit

import httpx

from app.errors import DetectionError

MAX_REDIRECTS = 3
_BLOCKED_SUFFIXES = (".local", ".localhost", ".localdomain", ".internal")
_BLOCKED_HOSTS = {
    "localhost",
    "localhost.localdomain",
    "metadata.google.internal",
    "metadata.google",
}

Resolver = Callable[..., list]


def _canonical_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address):
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        return ip.ipv4_mapped
    return ip


def ip_is_public(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    ip = _canonical_ip(ip)
    return bool(ip.is_global) and not ip.is_multicast


def parse_ip_literal(host: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        return ipaddress.ip_address(host)
    except ValueError:
        pass
    if host.isdigit():
        try:
            return ipaddress.ip_address(int(host))
        except ValueError:
            return None
    if host.lower().startswith("0x"):
        try:
            return ipaddress.ip_address(int(host, 16))
        except ValueError:
            return None
    return None


def looks_numeric_host(host: str) -> bool:
    """True for dotted numbers, integers, and hex so odd IP spellings cannot slip through."""
    lowered = host.lower()
    if lowered.startswith("0x") or ":" in host:
        return True
    return bool(host) and all(character.isdigit() or character == "." for character in host)


def host_is_blocked_name(host: str) -> bool:
    lowered = host.strip().lower().rstrip(".")
    if lowered in _BLOCKED_HOSTS:
        return True
    return any(lowered.endswith(suffix) for suffix in _BLOCKED_SUFFIXES)


def assert_safe_url(url: str, *, resolver: Resolver = socket.getaddrinfo) -> str:
    """Return ``url`` when it is an http(s) URL whose host resolves to public IPs.

    Raises DetectionError(url_blocked) otherwise. Every redirect hop must be
    checked again by the caller.
    """
    if not url or len(url) > 2048:
        raise DetectionError("url_blocked", "url length")
    parts = urlsplit(url.strip())
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        raise DetectionError("url_blocked", "scheme or host")
    if parts.username or parts.password:
        raise DetectionError("url_blocked", "embedded credentials")
    host = parts.hostname
    if host_is_blocked_name(host):
        raise DetectionError("url_blocked", "blocked hostname")
    literal = parse_ip_literal(host)
    if literal is not None:
        if not ip_is_public(literal):
            raise DetectionError("url_blocked", "non-public ip")
        return url
    if looks_numeric_host(host):
        raise DetectionError("url_blocked", "unparsed numeric host")
    try:
        infos = resolver(host, parts.port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise DetectionError("fetch_failed", "dns failure") from exc
    if not infos:
        raise DetectionError("fetch_failed", "dns empty")
    for info in infos:
        address = info[4][0]
        try:
            ip = ipaddress.ip_address(address)
        except ValueError as exc:
            raise DetectionError("url_blocked", "unparsed address") from exc
        if not ip_is_public(ip):
            raise DetectionError("url_blocked", "resolved to non-public ip")
    return url


async def fetch_media(
    url: str,
    *,
    max_bytes: int,
    timeout: float,
    resolver: Resolver = socket.getaddrinfo,
    client: httpx.AsyncClient | None = None,
) -> bytes:
    """GET ``url`` directly (no HTTP proxy) with a size cap and safe redirects."""
    current = assert_safe_url(url, resolver=resolver)
    owns_client = client is None
    http = client or httpx.AsyncClient(
        timeout=httpx.Timeout(timeout),
        follow_redirects=False,
        trust_env=False,
    )
    try:
        return await _fetch_checked(http, current, max_bytes=max_bytes, resolver=resolver)
    finally:
        if owns_client:
            await http.aclose()


async def _fetch_checked(
    client: httpx.AsyncClient,
    url: str,
    *,
    max_bytes: int,
    resolver: Resolver,
) -> bytes:
    current = url
    for _hop in range(MAX_REDIRECTS + 1):
        try:
            async with client.stream("GET", current) as response:
                if response.status_code in {301, 302, 303, 307, 308}:
                    location = response.headers.get("location")
                    if not location:
                        raise DetectionError("fetch_failed", "redirect without location")
                    current = assert_safe_url(urljoin(current, location), resolver=resolver)
                    continue
                if response.status_code != 200:
                    raise DetectionError("fetch_failed", f"http {response.status_code}")
                data = bytearray()
                async for chunk in response.aiter_bytes():
                    data.extend(chunk)
                    if len(data) > max_bytes:
                        raise DetectionError("payload_too_large", "fetched body too large")
                if not data:
                    raise DetectionError("invalid_input", "fetched empty body")
                return bytes(data)
        except DetectionError:
            raise
        except httpx.TimeoutException as exc:
            raise DetectionError("fetch_failed", "timeout") from exc
        except httpx.HTTPError as exc:
            raise DetectionError("fetch_failed", type(exc).__name__) from exc
    raise DetectionError("fetch_failed", "too many redirects")
