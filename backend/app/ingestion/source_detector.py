from urllib.parse import urlsplit


def detect_source(url: str) -> tuple[str, str]:
    """Return the platform and content type associated with a public URL."""
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower().rstrip(".")
    path = parsed.path.lower()

    def is_domain(domain: str) -> bool:
        return host == domain or host.endswith("." + domain)

    if is_domain("youtube.com") or host == "youtu.be":
        return "youtube", "video"

    if is_domain("instagram.com"):
        if "/reel/" in path or "/reels/" in path:
            return "instagram", "reel"
        return "instagram", "post"

    if is_domain("reddit.com") or is_domain("redd.it"):
        return "reddit", "post"

    if is_domain("x.com") or is_domain("twitter.com"):
        return "x", "post"

    if is_domain("pinterest.com") or is_domain("pin.it"):
        return "pinterest", "pin"

    if is_domain("tiktok.com"):
        return "tiktok", "video"

    return "web", "article"
