import socket

import httpx
import pytest

from genveil.errors import MediaError
from genveil.ssrf import assert_public_http_url


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/a",
        "http://localhost/a",
        "http://10.1.2.3/a",
        "http://192.168.0.5/a",
        "http://169.254.169.254/latest/meta-data",
        "http://[::1]/a",
        "file:///etc/passwd",
        "http://metadata.google.internal/computeMetadata/v1/",
        "http://user:pass@example.com/a",
        "ftp://example.com/a",
    ],
)
def test_blocked_urls(url):
    with pytest.raises(MediaError) as caught:
        assert_public_http_url(url)
    assert caught.value.code == "fetch_error"


def test_redirect_to_loopback_is_blocked(monkeypatch):
    import asyncio

    def fake_getaddrinfo(host, port, *args, **kwargs):
        if host == "files.example":
            return [
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))
            ]
        raise socket.gaierror(host)

    monkeypatch.setattr("genveil.ssrf.socket.getaddrinfo", fake_getaddrinfo)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "files.example":
            return httpx.Response(
                302, headers={"location": "http://127.0.0.1/secret"}
            )
        raise AssertionError("private host was contacted")

    async def run():
        from genveil.detect import fetch_public_url

        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as client:
            with pytest.raises(MediaError) as caught:
                await fetch_public_url(
                    "http://files.example/clip.mp4",
                    limit=1024,
                    client=client,
                )
            assert caught.value.code == "fetch_error"

    asyncio.run(run())
