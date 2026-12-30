import re
from ipaddress import ip_address
from urllib.parse import (
    parse_qs,
    parse_qsl,
    urlencode,
    urlsplit,
    urlunsplit,
)

import socket


TRACKING_PARAMETERS = {
    "fbclid",
    "gclid",
    "dclid",
    "mc_cid",
    "mc_eid",
}


def validate_url(url: str) -> str:
    """
    Validate a URL before the backend attempts to fetch it.

    Returns the normalized URL if it passes basic validation.
    """

    try:
        parsed = urlsplit(url.strip())
    except ValueError:
        raise ValueError("Invalid URL")

    # Only allow HTTP and HTTPS.
    if parsed.scheme.lower() not in {"http", "https"}:
        raise ValueError("Only HTTP and HTTPS URLs are allowed")

    # A hostname is required.
    if not parsed.hostname:
        raise ValueError("URL must contain a hostname")

    # Reject embedded credentials such as user:password@host.
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("URLs containing credentials are not allowed")

    # Validate the port.
    try:
        port = parsed.port
    except ValueError:
        raise ValueError("Invalid port")

    # Only allow standard web ports.
    if port is not None and port not in {80, 443}:
        raise ValueError("Only ports 80 and 443 are allowed")

    hostname = parsed.hostname.lower().rstrip(".")

    # Reject localhost and its subdomains.
    if hostname == "localhost" or hostname.endswith(".localhost"):
        raise ValueError("Localhost URLs are not allowed")

    # Reject obvious local hostnames without a public DNS suffix.
    if "." not in hostname and hostname != "localhost":
        raise ValueError("Local hostnames are not allowed")

    # If the hostname is an IP address, reject non-public addresses.
    try:
        address = ip_address(hostname)

        if not address.is_global:
            raise ValueError("Non-public IP addresses are not allowed")

    except ValueError as error:
        if str(error) == "Non-public IP addresses are not allowed":
            raise

        # Not an IP address; DNS validation happens during fetching.
        pass

    return url


def youtube_video_id(url: str) -> str | None:
    """Return the video ID for any common YouTube URL form, else None."""

    parsed = urlsplit(url.strip())
    host = (parsed.hostname or "").lower().rstrip(".")
    parts = [part for part in parsed.path.split("/") if part]
    video_id = ""

    if host == "youtu.be":
        video_id = parts[0] if parts else ""
    elif host == "youtube.com" or host.endswith(".youtube.com"):
        if parsed.path == "/watch":
            video_id = parse_qs(parsed.query).get("v", [""])[0]
        elif len(parts) >= 2 and parts[0] in {"shorts", "embed", "live"}:
            video_id = parts[1]

    if re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
        return video_id

    return None


def canonicalize_url(url: str) -> str:
    """
    Normalize a URL to help identify duplicate documents.
    """

    # One video has many URL forms; they must count as one document.
    video_id = youtube_video_id(url)

    if video_id is not None:
        return f"https://www.youtube.com/watch?v={video_id}"

    parsed = urlsplit(url.strip())

    scheme = parsed.scheme.lower()
    hostname = parsed.hostname.lower().rstrip(".")

    # Remove default ports.
    port = parsed.port

    if port is None or (scheme == "http" and port == 80) or (
        scheme == "https" and port == 443
    ):
        netloc = hostname
    else:
        netloc = f"{hostname}:{port}"

    # Preserve meaningful query parameters.
    query_parameters = []

    for key, value in parse_qsl(
        parsed.query,
        keep_blank_values=True,
    ):
        key_lower = key.lower()

        if key_lower.startswith("utm_"):
            continue

        if key_lower in TRACKING_PARAMETERS:
            continue

        query_parameters.append((key, value))

    query = urlencode(query_parameters)

    path = parsed.path or "/"

    return urlunsplit(
        (
            scheme,
            netloc,
            path,
            query,
            "",  # Remove fragment.
        )
    )
