import asyncio
from uuid import uuid4

import pytest
from sqlalchemy import delete, select
from youtube_transcript_api import IpBlocked, NoTranscriptFound, TranscriptsDisabled

import app.ingestion.service as service
import app.ingestion.youtube_transcript as transcript
from app.database import SessionLocal
from app.ingestion.url_utils import canonicalize_url
from app.models import Chunk, Document, User


VIDEO_ID = "dQw4w9WgXcQ"
VIDEO_URL = f"https://youtu.be/{VIDEO_ID}"


@pytest.mark.parametrize(
    "url",
    [
        VIDEO_URL + "?si=abc",
        f"https://www.youtube.com/watch?v={VIDEO_ID}&list=x&t=30s",
        f"https://m.youtube.com/watch?v={VIDEO_ID}",
        f"https://youtube.com/shorts/{VIDEO_ID}",
        f"https://www.youtube.com/embed/{VIDEO_ID}",
        f"https://www.youtube.com/live/{VIDEO_ID}",
    ],
)
def test_youtube_url_forms_share_one_canonical_url(url):
    assert canonicalize_url(url) == f"https://www.youtube.com/watch?v={VIDEO_ID}"


def test_lookalike_host_is_not_treated_as_youtube():
    url = f"https://notyoutube.com/watch?v={VIDEO_ID}"

    assert canonicalize_url(url) == url


@pytest.mark.parametrize(
    "library_error, code",
    [
        (TranscriptsDisabled(VIDEO_ID), "TRANSCRIPT_UNAVAILABLE"),
        (NoTranscriptFound(VIDEO_ID, ["en"], []), "TRANSCRIPT_UNAVAILABLE"),
        (IpBlocked(VIDEO_ID), "TRANSCRIPT_BLOCKED"),
        (ConnectionError("offline"), "TRANSCRIPT_FETCH_FAILED"),
    ],
)
def test_caption_errors_are_distinguished(monkeypatch, library_error, code):
    class FailingApi:
        def fetch(self, *args, **kwargs):
            raise library_error

    monkeypatch.setattr(transcript, "YouTubeTranscriptApi", FailingApi)

    with pytest.raises(transcript.TranscriptUnavailableError) as raised:
        transcript.fetch_youtube_transcript(VIDEO_URL)

    assert raised.value.code == code


def run_ingestion(monkeypatch, fake_fetch):
    monkeypatch.setattr(service, "fetch_youtube_transcript", fake_fetch)
    monkeypatch.setattr(service, "fetch_youtube_title", lambda url: "A talk")
    monkeypatch.setattr(service, "count_tokens", lambda text: len(text.split()))
    monkeypatch.setattr(
        service, "generate_embeddings", lambda texts: [[0.1] * 384 for _ in texts]
    )

    db = SessionLocal()
    user = User(email=f"yt-{uuid4().hex}@example.com", password_hash="x")
    document = Document(
        user=user,
        original_url=VIDEO_URL,
        canonical_url=canonicalize_url(VIDEO_URL),
        source_platform="youtube",
        content_type="video",
    )
    db.add(document)
    db.commit()

    try:
        result = asyncio.run(service.process_document(db, document))
        chunks = db.scalars(
            select(Chunk).where(Chunk.document_id == result.id)
        ).all()
        return result.status, result.error_code, result.content, [
            (chunk.content, chunk.start_seconds, chunk.end_seconds)
            for chunk in chunks
        ]
    finally:
        db.execute(delete(User).where(User.id == user.id))
        db.commit()
        db.close()


def test_youtube_ingestion_keeps_timestamps(monkeypatch):
    def fake_fetch(url):
        return transcript.VideoTranscript(
            video_id=VIDEO_ID,
            content="Pages are shared.\nWrites copy them.",
            segments=[
                transcript.TranscriptSegment("Pages are shared.", 1.0, 3.0),
                transcript.TranscriptSegment("Writes copy them.", 3.0, 6.0),
            ],
            language="en",
            is_generated=False,
        )

    status, error_code, content, chunks = run_ingestion(monkeypatch, fake_fetch)

    assert (status, error_code) == ("ready", None)
    assert chunks == [(content, 1.0, 6.0)]


def test_blocked_request_is_recorded(monkeypatch):
    def fake_fetch(url):
        raise transcript.TranscriptBlockedError("blocked")

    status, error_code, _, chunks = run_ingestion(monkeypatch, fake_fetch)

    assert (status, error_code, chunks) == ("failed", "TRANSCRIPT_BLOCKED", [])
