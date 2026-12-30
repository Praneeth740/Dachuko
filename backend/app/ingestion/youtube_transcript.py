import re
import json
from dataclasses import dataclass
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import urlopen

from youtube_transcript_api import YouTubeTranscriptApi

from app.ingestion.chunker import TextChunk, chunk_text


class TranscriptUnavailableError(Exception):
    pass


@dataclass
class TranscriptSegment:
    text: str
    start: float
    end: float


@dataclass
class VideoTranscript:
    video_id: str
    content: str
    segments: list[TranscriptSegment]
    language: str
    is_generated: bool


def extract_video_id(url: str) -> str:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()

    if host == "youtu.be":
        video_id = parsed.path.strip("/").split("/")[0]
    elif host.endswith("youtube.com"):
        if parsed.path == "/watch":
            video_id = parse_qs(parsed.query).get("v", [""])[0]
        else:
            parts = [part for part in parsed.path.split("/") if part]
            video_id = parts[1] if len(parts) >= 2 and parts[0] in {
                "shorts", "embed", "live"
            } else ""
    else:
        video_id = ""

    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
        raise TranscriptUnavailableError("This does not appear to be a valid YouTube video URL.")

    return video_id


def fetch_youtube_title(url: str) -> str | None:
    """Fetch the public video title through YouTube's oEmbed endpoint."""
    endpoint = "https://www.youtube.com/oembed?" + urlencode({
        "url": url,
        "format": "json",
    })

    try:
        with urlopen(endpoint, timeout=10) as response:
            metadata = json.loads(response.read().decode("utf-8"))

        title = metadata.get("title")
        return title.strip() if isinstance(title, str) and title.strip() else None
    except Exception:
        # Metadata failure should not prevent transcript indexing.
        return None


def fetch_youtube_transcript(url: str) -> VideoTranscript:
    video_id = extract_video_id(url)

    try:
        fetched = YouTubeTranscriptApi().fetch(
            video_id,
            languages=["en", "hi"],
        )
    except Exception as error:
        raise TranscriptUnavailableError(
            "We couldn't retrieve captions for this video. It may have no "
            "English/Hindi captions, or YouTube may temporarily block transcript access."
        ) from error

    segments = []
    for snippet in fetched:
        text = snippet.text.strip()
        if text:
            segments.append(
                TranscriptSegment(
                    text=text,
                    start=float(snippet.start),
                    end=float(snippet.start + snippet.duration),
                )
            )

    if not segments:
        raise TranscriptUnavailableError("This video has no usable transcript.")

    content = "\n".join(segment.text for segment in segments)

    return VideoTranscript(
        video_id=video_id,
        content=content,
        segments=segments,
        language=fetched.language_code,
        is_generated=fetched.is_generated,
    )


def chunk_transcript(
    segments: list[TranscriptSegment],
    token_counter,
) -> list[TextChunk]:
    content = "\n".join(segment.text for segment in segments)
    chunks = chunk_text(content, token_counter=token_counter)

    # Map each character range back to the transcript's time range.
    segment_spans = []
    cursor = 0

    for segment in segments:
        start = cursor
        end = start + len(segment.text)
        segment_spans.append((start, end, segment.start, segment.end))
        cursor = end + 1  # newline separator

    timestamped = []

    for chunk in chunks:
        overlapping = [
            span for span in segment_spans
            if span[0] < chunk.end_char and span[1] > chunk.start_char
        ]

        if not overlapping:
            continue

        chunk.start_seconds = overlapping[0][2]
        chunk.end_seconds = overlapping[-1][3]
        timestamped.append(chunk)

    return timestamped
