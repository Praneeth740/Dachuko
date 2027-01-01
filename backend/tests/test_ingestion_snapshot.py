"""Exact ingestion output, recorded before the universal content refactor.

The expected values were produced by the previous code. They must not change.
"""

import asyncio
import hashlib
from uuid import uuid4

import pytest
from sqlalchemy import delete, select

import app.ingestion.service as service
import app.ingestion.youtube_transcript as transcript
from app.database import SessionLocal
from app.ingestion.extractor import ExtractedArticle
from app.ingestion.fetcher import FetchedPage
from app.models import Chunk, Document, User


ARTICLE = "\n\n".join(
    " ".join(f"Paragraph {p} sentence {s} explains paging." for s in range(20))
    for p in range(6)
)
SEGMENTS = [
    transcript.TranscriptSegment(f"Point {i} is about shared memory.", i * 2.0, i * 2.0 + 2.5)
    for i in range(80)
]
TRANSCRIPT = "\n".join(segment.text for segment in SEGMENTS)


def ingest(monkeypatch, platform):
    async def fake_fetch_page(url):
        return FetchedPage(url=url, html="<html/>", content_type="text/html", status_code=200)

    monkeypatch.setattr(service, "fetch_page", fake_fetch_page)
    monkeypatch.setattr(
        service, "extract_article",
        lambda html, url: ExtractedArticle(title="Paging", content=ARTICLE),
    )
    monkeypatch.setattr(
        service, "fetch_youtube_transcript",
        lambda url: transcript.VideoTranscript("dQw4w9WgXcQ", TRANSCRIPT, SEGMENTS, "en", True),
    )
    monkeypatch.setattr(service, "fetch_youtube_title", lambda url: "A talk")
    monkeypatch.setattr(service, "count_tokens", lambda text: len(text.split()))
    monkeypatch.setattr(
        service, "generate_embeddings", lambda texts: [[0.1] * 384 for _ in texts]
    )

    db = SessionLocal()
    user = User(email=f"snap-{uuid4().hex}@example.com", password_hash="x")
    document = Document(
        user=user,
        original_url="https://youtu.be/dQw4w9WgXcQ",
        canonical_url=f"https://example.com/{uuid4().hex}",
        source_platform=platform,
    )
    db.add(document)
    db.commit()

    try:
        asyncio.run(service.process_document(db, document))
        rows = db.scalars(
            select(Chunk).where(Chunk.document_id == document.id).order_by(Chunk.chunk_index)
        ).all()
        chunks = [
            (c.chunk_index, c.start_char, c.end_char, c.token_count, c.start_seconds, c.end_seconds)
            for c in rows
        ]
        assert all(document.content[c.start_char:c.end_char] == c.content for c in rows)
        return document.status, document.title, document.content, document.content_hash, chunks
    finally:
        db.execute(delete(User).where(User.id == user.id))
        db.commit()
        db.close()


@pytest.mark.parametrize(
    "platform, title, content, expected_chunks",
    [
        ("web", "Paging", ARTICLE, [
            (0, 0, 1456, 216, None, None),
            (1, 1252, 2712, 216, None, None),
            (2, 2513, 3971, 216, None, None),
            (3, 3767, 4864, 162, None, None),
        ]),
        ("youtube", "A talk", TRANSCRIPT, [
            (0, 0, 1177, 216, 0.0, 72.5),
            (1, 1013, 2200, 216, 62.0, 134.5),
            (2, 2036, 2629, 108, 124.0, 160.5),
        ]),
    ],
)
def test_output_is_unchanged(monkeypatch, platform, title, content, expected_chunks):
    status, got_title, got_content, content_hash, chunks = ingest(monkeypatch, platform)

    assert (status, got_title, got_content) == ("ready", title, content)
    assert content_hash == hashlib.sha256(content.encode()).hexdigest()
    assert chunks == expected_chunks
