import asyncio
import socket

import pytest

from app.ingestion import fetcher


class FakeResolver:
    def __init__(self, results):
        self.results = results

    async def resolve(self, host, port, family):
        return self.results

    async def close(self):
        pass


def dns_result(address):
    return {
        "hostname": "example.com",
        "host": address,
        "port": 443,
        "family": socket.AF_INET,
        "proto": 0,
        "flags": 0,
    }


def test_public_resolver_accepts_public_ip(monkeypatch):
    fake = FakeResolver([dns_result("8.8.8.8")])

    monkeypatch.setattr(
        fetcher.aiohttp.resolver,
        "DefaultResolver",
        lambda: fake,
    )

    resolver = fetcher.PublicResolver()

    result = asyncio.run(
        resolver.resolve("example.com", 443, socket.AF_INET)
    )

    assert result[0]["host"] == "8.8.8.8"


def test_public_resolver_rejects_private_ip(monkeypatch):
    fake = FakeResolver([dns_result("192.168.1.10")])

    monkeypatch.setattr(
        fetcher.aiohttp.resolver,
        "DefaultResolver",
        lambda: fake,
    )

    resolver = fetcher.PublicResolver()

    with pytest.raises(fetcher.UnsafeAddressError):
        asyncio.run(
            resolver.resolve("example.com", 443, socket.AF_INET)
        )


class FakeContent:
    def __init__(self, chunks):
        self.chunks = chunks

    async def iter_chunked(self, size):
        for chunk in self.chunks:
            yield chunk


class FakeResponse:
    def __init__(
        self,
        status=200,
        headers=None,
        chunks=None,
        charset="utf-8",
    ):
        self.status = status
        self.headers = headers or {
            "Content-Type": "text/html; charset=utf-8"
        }
        self.content = FakeContent(chunks or [b"<html>Hello</html>"])
        self.charset = charset

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        pass


class FakeSession:
    def __init__(self, responses):
        self.responses = iter(responses)

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        pass

    def get(self, url, allow_redirects):
        assert allow_redirects is False
        return next(self.responses)


def mock_http_client(monkeypatch, responses):
    monkeypatch.setattr(
        fetcher.aiohttp,
        "TCPConnector",
        lambda **kwargs: object(),
    )

    monkeypatch.setattr(
        fetcher.aiohttp,
        "ClientSession",
        lambda **kwargs: FakeSession(responses),
    )


def test_fetch_page_success(monkeypatch):
    response = FakeResponse(
        chunks=[b"<html>", b"Article content", b"</html>"]
    )

    mock_http_client(monkeypatch, [response])

    result = asyncio.run(
        fetcher.fetch_page("https://example.com/article")
    )

    assert result.status_code == 200
    assert result.content_type == "text/html"
    assert "Article content" in result.html


def test_fetch_page_rejects_unsupported_content_type(monkeypatch):
    response = FakeResponse(
        headers={"Content-Type": "application/pdf"}
    )

    mock_http_client(monkeypatch, [response])

    with pytest.raises(fetcher.FetchError) as error:
        asyncio.run(
            fetcher.fetch_page("https://example.com/article")
        )

    assert error.value.code == "UNSUPPORTED_CONTENT_TYPE"


def test_fetch_page_rejects_large_response(monkeypatch):
    monkeypatch.setattr(fetcher, "MAX_RESPONSE_BYTES", 5)

    response = FakeResponse(
        headers={"Content-Type": "text/html"},
        chunks=[b"123456"],
    )

    mock_http_client(monkeypatch, [response])

    with pytest.raises(fetcher.FetchError) as error:
        asyncio.run(
            fetcher.fetch_page("https://example.com/article")
        )

    assert error.value.code == "RESPONSE_TOO_LARGE"


def test_fetch_page_rejects_unsafe_redirect(monkeypatch):
    response = FakeResponse(
        status=302,
        headers={
            "Location": "http://127.0.0.1/admin"
        },
    )

    mock_http_client(monkeypatch, [response])

    with pytest.raises(fetcher.FetchError) as error:
        asyncio.run(
            fetcher.fetch_page("https://example.com/article")
        )

    assert error.value.code == "UNSAFE_REDIRECT"
