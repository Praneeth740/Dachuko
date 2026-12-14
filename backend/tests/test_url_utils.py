import pytest

from app.ingestion.url_utils import (
    canonicalize_url,
    validate_url,
)


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com",
        "http://example.com/article",
        "https://example.com:443/article",
        "https://8.8.8.8/article",
    ],
)
def test_valid_urls(url):
    assert validate_url(url) == url


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.com/article",
        "file:///etc/passwd",
        "http://localhost",
        "http://127.0.0.1",
        "http://192.168.1.10",
        "http://10.0.0.1",
        "http://example.com:8080/article",
        "http://user:password@example.com",
        "http://internal-server/article",
    ],
)
def test_invalid_urls(url):
    with pytest.raises(ValueError):
        validate_url(url)


def test_canonicalization_removes_fragment():
    url = "https://example.com/article#comments"

    result = canonicalize_url(url)

    assert result == "https://example.com/article"


def test_canonicalization_removes_tracking_parameters():
    url = (
        "https://example.com/article"
        "?id=123&utm_source=twitter&fbclid=abc"
    )

    result = canonicalize_url(url)

    assert result == "https://example.com/article?id=123"


def test_canonicalization_normalizes_hostname_and_scheme():
    url = "HTTPS://Example.COM:443/article"

    result = canonicalize_url(url)

    assert result == "https://example.com/article"


def test_canonicalization_preserves_meaningful_query_parameters():
    url = "https://example.com/article?id=123&page=2"

    result = canonicalize_url(url)

    assert result == url
