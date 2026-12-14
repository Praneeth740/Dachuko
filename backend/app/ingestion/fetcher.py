import asyncio
import socket
from dataclasses import dataclass
from ipaddress import ip_address
from urllib.parse import urljoin

import aiohttp

from app.ingestion.url_utils import validate_url


MAX_RESPONSE_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_REDIRECTS = 5

REDIRECT_STATUSES = {301, 302, 303, 307, 308}

ALLOWED_CONTENT_TYPES = {
    "text/html",
    "application/xhtml+xml",
}


class FetchError(Exception):
    """An error that occurred while safely fetching a webpage."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class UnsafeAddressError(OSError):
    """Raised when DNS resolves a hostname to a non-public address."""


@dataclass
class FetchedPage:
    url: str
    html: str
    content_type: str
    status_code: int


class PublicResolver(aiohttp.abc.AbstractResolver):
    """
    Resolve hostnames while rejecting non-public IP addresses.

    aiohttp uses the returned addresses for its actual connections.
    """

    def __init__(self):
        self.resolver = aiohttp.resolver.DefaultResolver()

    async def resolve(
        self,
        host: str,
        port: int = 0,
        family: int = socket.AF_INET,
    ):
        results = await self.resolver.resolve(
            host,
            port,
            family,
        )

        if not results:
            raise OSError("Hostname did not resolve")

        for result in results:
            address = ip_address(result["host"])

            if not address.is_global:
                raise UnsafeAddressError(
                    "Hostname resolved to a non-public IP address"
                )

        return results

    async def close(self):
        await self.resolver.close()


async def fetch_page(url: str) -> FetchedPage:
    """
    Safely fetch HTML from a public HTTP/HTTPS URL.

    Redirects are handled manually so every destination is validated.
    """

    try:
        current_url = validate_url(url)
    except ValueError as error:
        raise FetchError("INVALID_URL", str(error)) from error

    timeout = aiohttp.ClientTimeout(
        total=20,
        connect=5,
        sock_read=10,
    )

    connector = aiohttp.TCPConnector(
        resolver=PublicResolver(),
        use_dns_cache=False,
        limit=10,
    )

    headers = {
        "User-Agent": "DachukoBot/1.0",
        "Accept": "text/html,application/xhtml+xml",
    }

    try:
        async with aiohttp.ClientSession(
            connector=connector,
            timeout=timeout,
            headers=headers,
        ) as session:

            for redirect_count in range(MAX_REDIRECTS + 1):

                async with session.get(
                    current_url,
                    allow_redirects=False,
                ) as response:

                    # Handle redirects ourselves.
                    if response.status in REDIRECT_STATUSES:

                        if redirect_count == MAX_REDIRECTS:
                            raise FetchError(
                                "TOO_MANY_REDIRECTS",
                                "The webpage exceeded the redirect limit",
                            )

                        location = response.headers.get("Location")

                        if not location:
                            raise FetchError(
                                "INVALID_REDIRECT",
                                "Redirect response has no Location header",
                            )

                        # A relative redirect must be resolved against
                        # the URL that returned the redirect.
                        next_url = urljoin(current_url, location)

                        try:
                            current_url = validate_url(next_url)
                        except ValueError as error:
                            raise FetchError(
                                "UNSAFE_REDIRECT",
                                str(error),
                            ) from error

                        continue

                    # We only accept successful responses.
                    if response.status != 200:
                        raise FetchError(
                            "HTTP_ERROR",
                            f"Website returned HTTP {response.status}",
                        )

                    content_type = (
                        response.headers
                        .get("Content-Type", "")
                        .split(";", 1)[0]
                        .strip()
                        .lower()
                    )

                    if content_type not in ALLOWED_CONTENT_TYPES:
                        raise FetchError(
                            "UNSUPPORTED_CONTENT_TYPE",
                            f"Expected HTML but received {content_type or 'unknown'}",
                        )

                    # Content-Length is an early rejection only.
                    # It cannot replace the actual streaming size limit.
                    content_length = response.headers.get("Content-Length")

                    if content_length:
                        try:
                            if int(content_length) > MAX_RESPONSE_BYTES:
                                raise FetchError(
                                    "RESPONSE_TOO_LARGE",
                                    "Webpage exceeds the 5 MB size limit",
                                )
                        except ValueError:
                            raise FetchError(
                                "INVALID_CONTENT_LENGTH",
                                "Website returned an invalid Content-Length",
                            )

                    # Read incrementally so a large response cannot
                    # consume unlimited memory.
                    body = bytearray()

                    async for part in response.content.iter_chunked(64 * 1024):
                        body.extend(part)

                        if len(body) > MAX_RESPONSE_BYTES:
                            raise FetchError(
                                "RESPONSE_TOO_LARGE",
                                "Webpage exceeds the 5 MB size limit",
                            )

                    charset = response.charset or "utf-8"

                    try:
                        html = bytes(body).decode(
                            charset,
                            errors="replace",
                        )
                    except LookupError:
                        html = bytes(body).decode(
                            "utf-8",
                            errors="replace",
                        )

                    return FetchedPage(
                        url=current_url,
                        html=html,
                        content_type=content_type,
                        status_code=response.status,
                    )

    except FetchError:
        raise

    except UnsafeAddressError as error:
        raise FetchError(
            "UNSAFE_DESTINATION",
            "The hostname resolved to a non-public IP address",
        ) from error

    except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as error:
        raise FetchError(
            "FETCH_FAILED",
            "Could not safely retrieve the webpage",
        ) from error

    raise FetchError(
        "FETCH_FAILED",
        "Could not retrieve the webpage",
    )
