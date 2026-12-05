import asyncio
import ipaddress
import socket

import httpx
import pytest

from app.errors import DetectionError
from app.fetch import assert_safe_url, fetch_media, ip_is_public, parse_ip_literal
from app.redact import push_secrets, redact, reset_secrets


def test_public_and_private_ips():
    assert ip_is_public(ipaddress.ip_address("8.8.8.8"))
    assert ip_is_public(ipaddress.ip_address("1.1.1.1"))
    for blocked in (
        "127.0.0.1",
        "10.1.2.3",
        "192.168.0.4",
        "172.16.0.1",
        "169.254.169.254",
        "100.64.0.1",
        "0.0.0.0",
        "::1",
        "fc00::1",
        "fe80::1",
    ):
        assert not ip_is_public(ipaddress.ip_address(blocked))


def test_decimal_and_hex_literals_map_to_loopback():
    assert parse_ip_literal("2130706433") == ipaddress.ip_address("127.0.0.1")
    assert parse_ip_literal("0x7f000001") == ipaddress.ip_address("127.0.0.1")


def _blocked(url: str, resolver=None) -> str:
    kwargs = {}
    if resolver is not None:
        kwargs["resolver"] = resolver
    with pytest.raises(DetectionError) as caught:
        assert_safe_url(url, **kwargs)
    return caught.value.reason


def test_blocks_local_and_odd_spellings_without_dns():
    def explode(*_args, **_kwargs):
        raise AssertionError("resolver should not be called")

    assert _blocked("http://127.0.0.1/latest/meta-data", explode) == "url_blocked"
    assert _blocked("http://169.254.169.254/", explode) == "url_blocked"
    assert _blocked("http://2130706433/secret", explode) == "url_blocked"
    assert _blocked("http://0x7f000001/", explode) == "url_blocked"
    assert _blocked("http://0177.0.0.1/", explode) == "url_blocked"
    assert _blocked("http://127.1/", explode) == "url_blocked"
    assert _blocked("http://localhost/admin", explode) == "url_blocked"
    assert _blocked("http://metadata.google.internal/", explode) == "url_blocked"
    assert _blocked("file:///etc/passwd", explode) == "url_blocked"
    assert _blocked("http://user:pass@example.com/a", explode) == "url_blocked"
    assert assert_safe_url("https://1.1.1.1/image.jpg", resolver=explode) == "https://1.1.1.1/image.jpg"


def test_blocks_dns_answers_that_are_not_public():
    def resolver(host, _port, type):
        assert type == socket.SOCK_STREAM
        if host == "evil.test":
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.5", 0))]
        if host == "mixed.test":
            return [
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 0)),
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 0)),
            ]
        if host == "ok.test":
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 0))]
        raise socket.gaierror("no such host")

    assert _blocked("http://evil.test/a.jpg", resolver) == "url_blocked"
    assert _blocked("https://mixed.test/a.jpg", resolver) == "url_blocked"
    assert assert_safe_url("https://ok.test/a.jpg", resolver=resolver).startswith("https://ok.test/")
    assert _blocked("https://missing.test/a.jpg", resolver) == "fetch_failed"


def test_redirect_to_a_private_address_is_not_followed():
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        if request.url.host == "1.1.1.1":
            return httpx.Response(302, headers={"location": "http://169.254.169.254/latest"})
        raise AssertionError(f"followed {request.url}")

    async def run():
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport, follow_redirects=False) as client:
            return await fetch_media(
                "http://1.1.1.1/photo.jpg",
                max_bytes=1000,
                timeout=5,
                client=client,
            )

    with pytest.raises(DetectionError) as caught:
        asyncio.run(run())
    assert caught.value.reason == "url_blocked"
    assert seen == ["http://1.1.1.1/photo.jpg"]


def test_redact_strips_bearer_keys_and_exact_secrets():
    token = push_secrets("custom-key-abcdefghij")
    try:
        text = (
            "Authorization: Bearer sk-or-v1-supersecretkey123 "
            "custom-key-abcdefghij "
            "X-OpenRouter-Api-Key: sk-or-another-key"
        )
        cleaned = redact(text)
    finally:
        reset_secrets(token)
    assert "sk-or-v1-supersecretkey123" not in cleaned
    assert "sk-or-another-key" not in cleaned
    assert "custom-key-abcdefghij" not in cleaned
    assert "[REDACTED]" in cleaned
