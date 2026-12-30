import json
from dataclasses import dataclass
from urllib.parse import urlencode
from urllib.request import urlopen

from youtube_transcript_api import (
    NoTranscriptFound,
    RequestBlocked,
    TranscriptsDisabled,
    YouTubeTranscriptApi,
)

from app.ingestion.chunker import TextChunk, chunk_text
from app.ingestion.url_utils import youtube_video_id


class TranscriptUnavailableError(Exception):
    """The video has no transcript that we can use."""

    code = "TRANSCRIPT_UNAVAILABLE"


class TranscriptBlockedError(TranscriptUnavailableError):
    """YouTube refused the request; captions may well exist."""

    code = "TRANSCRIPT_BLOCKED"


class TranscriptFetchError(TranscriptUnavailableError):
    """Any other retrieval failure, such as a network or parsing error."""

    code = "TRANSCRIPT_FETCH_FAILED"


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
    video_id = youtube_video_id(url)

    if video_id is None:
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
    except (NoTranscriptFound, TranscriptsDisabled) as error:
        raise TranscriptUnavailableError(
            "This video has no English or Hindi captions."
        ) from error
    except RequestBlocked as error:  # includes IpBlocked
        raise TranscriptBlockedError(
            "YouTube is blocking transcript requests from this server. Try again later."
        ) from error
    except Exception as error:
        raise TranscriptFetchError(
            "We couldn't retrieve captions for this video. Please retry."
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
