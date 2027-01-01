"""Documents holding several modalities: building, storing and searching them."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

import app.routers.search as search
from app.database import SessionLocal
from app.dependencies import get_current_user
from app.ingestion.chunker import TextChunk
from app.ingestion.content import Segment, build_content
from app.ingestion.embedder import MODEL_NAME
from app.ingestion.persistence import PersistenceError, save_chunks
from app.main import app
from app.models import Chunk, Document, User


def words(text):
    return len(text.split())


def vector(*_):
    return [1.0] + [0.0] * 383


MIXED = [
    Segment("Caption about kernels.", "post_text", "manual_capture"),
    Segment("The speaker explains paging.", "transcript", "whisper", 1.0, 4.0),
    Segment("Slide reads PAGE TABLE.", "ocr", "tesseract", 2.0, 2.0),
    Segment("A whiteboard with boxes.", "visual_description", "local_vlm", 3.0, 5.0),
    Segment("They then cover forking.", "transcript", "whisper", 5.0, 8.0),
]


def test_readable_text_and_offsets():
    built = build_content(MIXED, words)

    assert built.content == (
        "Caption about kernels.\n\n"
        "The speaker explains paging.\n\n"
        "They then cover forking."
    )
    assert [c.chunk_index for c in built.chunks] == [0, 1, 2, 3, 4]

    for chunk, segment in zip(built.chunks, MIXED):
        assert chunk.content == segment.text
        assert (chunk.modality, chunk.extraction_method) == (segment.modality, segment.method)
        assert (chunk.start_seconds, chunk.end_seconds) == (segment.start_seconds, segment.end_seconds)

        if segment.modality in {"ocr", "visual_description"}:
            assert (chunk.start_char, chunk.end_char) == (None, None)
        else:
            assert built.content[chunk.start_char:chunk.end_char] == chunk.content


def test_different_metadata_is_not_merged():
    built = build_content(
        [
            Segment("Hello.", "transcript", "whisper", metadata={"language": "en"}),
            Segment("Namaste.", "transcript", "whisper", metadata={"language": "hi"}),
        ],
        words,
    )

    assert [c.source_metadata for c in built.chunks] == [{"language": "en"}, {"language": "hi"}]


def test_hash_covers_derived_text():
    first = build_content([Segment("Sign A", "ocr", "tesseract")], words)
    second = build_content([Segment("Sign B", "ocr", "tesseract")], words)

    assert first.content is None
    assert first.content_hash != second.content_hash


def test_unknown_modality_is_rejected():
    with pytest.raises(ValueError):
        Segment("x", "smell", "nose")


@pytest.fixture
def stored():
    """A YouTube document and a user, removed afterwards."""

    db = SessionLocal()
    user = User(email=f"mixed-{uuid4().hex}@example.com", password_hash="x")
    document = Document(
        user=user,
        original_url="https://youtu.be/dQw4w9WgXcQ",
        canonical_url=f"https://example.com/{uuid4().hex}",
        source_platform="youtube",
        content_type="video",
        status="ready",
    )
    db.add(document)
    db.commit()

    yield db, user, document

    db.rollback()
    db.execute(delete(User).where(User.id == user.id))
    db.commit()
    db.close()


def save(db, document, segments):
    built = build_content(segments, words)
    document.content = built.content
    save_chunks(db, document, built.chunks, [vector() for _ in built.chunks], MODEL_NAME)
    db.commit()


def test_mixed_document_is_persisted_and_searchable(stored, monkeypatch):
    db, user, document = stored
    save(db, document, MIXED)
    monkeypatch.setattr(search, "generate_embeddings", lambda texts: [vector()])
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)

    try:
        matches = client.get(
            f"/api/search/documents/{document.id}/matches", params={"q": "page table"}
        ).json()
        results = client.get("/api/search/hybrid", params={"q": "page table"}).json()
    finally:
        app.dependency_overrides.clear()

    # The keyword hit ranks first; semantic search returns every modality.
    assert matches[0]["modality"] == "ocr"
    assert matches[0]["extraction_method"] == "tesseract"
    assert matches[0]["timestamp_url"].endswith("t=2s")
    assert {m["modality"] for m in matches} == {s.modality for s in MIXED}
    assert [r["document_id"] for r in results] == [str(document.id)]
    assert results[0]["best_match_modality"] == "ocr"
    assert results[0]["matched_passages_count"] == 5


def test_derived_only_document_needs_no_content(stored):
    db, _, document = stored
    save(db, document, [Segment("Sign says exit", "ocr", "tesseract")])

    assert document.content is None
    assert db.scalar(select(Chunk.start_char).where(Chunk.document_id == document.id)) is None


@pytest.mark.parametrize(
    "modality, start, end",
    [("ocr", 0, 5), ("article_text", None, None), ("smell", 0, 5)],
)
def test_invalid_provenance_is_rejected(stored, modality, start, end):
    db, _, document = stored
    document.content = "alpha"
    chunk = TextChunk(0, "alpha", 1, start, end, modality=modality)

    with pytest.raises(PersistenceError):
        save_chunks(db, document, [chunk], [vector()], MODEL_NAME)


def test_database_rejects_half_an_offset_pair(stored):
    db, user, document = stored
    db.add(
        Chunk(document_id=document.id, user_id=user.id, chunk_index=0,
              content="alpha", start_char=0, end_char=None)
    )

    with pytest.raises(IntegrityError):
        db.commit()


def test_no_timestamp_link_outside_youtube():
    document = Document(original_url="https://x.com/a/status/1", source_platform="x")

    assert search.make_timestamp_url(document, 5.0) is None
