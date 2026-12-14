import asyncio
from uuid import uuid4

from sqlalchemy import delete, select

import app.ingestion.service as service
from app.database import SessionLocal
from app.ingestion.extractor import ExtractedArticle
from app.ingestion.fetcher import FetchedPage
from app.models import Chunk, Document, User


ARTICLE_CONTENT = (
    "Linux uses copy on write memory management. "
    "This allows processes to share memory pages efficiently. "
    "When a process modifies a shared page, the operating system "
    "creates a separate copy for that process."
)


def create_document(db):
    user = User(
        email=f"ingestion-{uuid4().hex}@example.com",
        password_hash="test-hash",
    )

    document = Document(
        user=user,
        original_url="https://example.com/linux",
        canonical_url=f"https://example.com/linux/{uuid4().hex}",
        status="pending",
    )

    db.add(document)
    db.commit()
    db.refresh(document)

    return user, document


def test_process_document_success(monkeypatch):
    db = SessionLocal()
    user, document = create_document(db)

    async def fake_fetch_page(url):
        return FetchedPage(
            url=url,
            html="<html>test</html>",
            content_type="text/html",
            status_code=200,
        )

    def fake_extract_article(html, source_url):
        return ExtractedArticle(
            title="Linux Copy on Write",
            content=ARTICLE_CONTENT,
        )

    def fake_embeddings(texts):
        return [[0.1] * 384 for _ in texts]

    monkeypatch.setattr(service, "fetch_page", fake_fetch_page)
    monkeypatch.setattr(service, "extract_article", fake_extract_article)
    monkeypatch.setattr(service, "count_tokens", lambda text: len(text.split()))
    monkeypatch.setattr(service, "generate_embeddings", fake_embeddings)

    try:
        result = asyncio.run(
            service.process_document(db, document)
        )

        saved_chunks = db.scalars(
            select(Chunk).where(
                Chunk.document_id == document.id
            )
        ).all()

        assert result.status == "ready"
        assert result.title == "Linux Copy on Write"
        assert result.content == ARTICLE_CONTENT
        assert result.content_hash is not None
        assert result.attempts == 1
        assert result.processing_started_at is None
        assert len(saved_chunks) > 0
        assert all(len(chunk.embedding) == 384 for chunk in saved_chunks)

    finally:
        db.execute(delete(User).where(User.id == user.id))
        db.commit()
        db.close()


def test_process_document_fetch_failure(monkeypatch):
    db = SessionLocal()
    user, document = create_document(db)

    async def fake_fetch_page(url):
        raise service.FetchError(
            "HTTP_ERROR",
            "Website returned HTTP 404",
        )

    monkeypatch.setattr(service, "fetch_page", fake_fetch_page)

    try:
        result = asyncio.run(
            service.process_document(db, document)
        )

        assert result.status == "failed"
        assert result.error_code == "HTTP_ERROR"
        assert result.attempts == 1
        assert result.processing_started_at is None

        saved_chunks = db.scalars(
            select(Chunk).where(
                Chunk.document_id == document.id
            )
        ).all()

        assert saved_chunks == []

    finally:
        db.execute(delete(User).where(User.id == user.id))
        db.commit()
        db.close()
