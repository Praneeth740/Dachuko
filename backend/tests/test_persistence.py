from uuid import uuid4
from sqlalchemy import delete, select
import pytest

from app.database import SessionLocal
from app.ingestion.chunker import TextChunk
from app.ingestion.persistence import PersistenceError, save_chunks
from app.models import Chunk, Document, User


EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"


@pytest.fixture
def stored_document():
    db = SessionLocal()

    user = User(
        email=f"persistence-{__import__('uuid').uuid4().hex}@example.com",
        password_hash="test-hash",
    )

    source = "alpha beta gamma"

    document = Document(
        user=user,
        original_url="https://example.com/article",
        canonical_url="https://example.com/article",
        title="Test article",
        content=source,
        status="pending",
    )

    db.add(document)
    db.commit()
    db.refresh(document)

    yield db, document

    db.execute(delete(User).where(User.id == user.id))
    db.commit()
    db.close()


def make_chunks():
    return [
        TextChunk(
            chunk_index=0,
            content="alpha",
            token_count=1,
            start_char=0,
            end_char=5,
        ),
        TextChunk(
            chunk_index=1,
            content="beta gamma",
            token_count=2,
            start_char=6,
            end_char=16,
        ),
    ]


def make_embeddings(count):
    return [[0.1] * 384 for _ in range(count)]


def test_save_chunks_persists_vectors(stored_document):
    db, document = stored_document

    chunks = make_chunks()
    embeddings = make_embeddings(len(chunks))

    save_chunks(
        db,
        document,
        chunks,
        embeddings,
        EMBEDDING_MODEL,
    )

    db.commit()

    saved_chunks = db.scalars(
        select(Chunk)
        .where(Chunk.document_id == document.id)
        .order_by(Chunk.chunk_index)
    ).all()

    assert len(saved_chunks) == 2

    first = saved_chunks[0]

    assert first.user_id == document.user_id
    assert first.content == "alpha"
    assert first.token_count == 1
    assert first.start_char == 0
    assert first.end_char == 5
    assert len(first.embedding) == 384
    assert first.embedding_model == EMBEDDING_MODEL


def test_save_chunks_replaces_existing_chunks(stored_document):
    db, document = stored_document

    chunks = make_chunks()

    save_chunks(
        db,
        document,
        chunks,
        make_embeddings(2),
        EMBEDDING_MODEL,
    )
    db.commit()

    replacement = [
        TextChunk(
            chunk_index=0,
            content="alpha",
            token_count=1,
            start_char=0,
            end_char=5,
        )
    ]

    save_chunks(
        db,
        document,
        replacement,
        make_embeddings(1),
        EMBEDDING_MODEL,
    )
    db.commit()

    saved_chunks = db.scalars(
        select(Chunk).where(Chunk.document_id == document.id)
    ).all()

    assert len(saved_chunks) == 1
    assert saved_chunks[0].chunk_index == 0


def test_invalid_embedding_does_not_replace_existing_chunks(
    stored_document,
):
    db, document = stored_document

    chunks = make_chunks()

    save_chunks(
        db,
        document,
        chunks,
        make_embeddings(2),
        EMBEDDING_MODEL,
    )
    db.commit()

    with pytest.raises(PersistenceError):
        save_chunks(
            db,
            document,
            chunks,
            [[0.1] * 10, [0.1] * 384],
            EMBEDDING_MODEL,
        )

    saved_chunks = db.scalars(
        select(Chunk)
        .where(Chunk.document_id == document.id)
        .order_by(Chunk.chunk_index)
    ).all()

    assert len(saved_chunks) == 2


def test_rollback_restores_previous_chunks(stored_document):
    db, document = stored_document

    chunks = make_chunks()

    save_chunks(
        db,
        document,
        chunks,
        make_embeddings(2),
        EMBEDDING_MODEL,
    )
    db.commit()

    replacement = [
        TextChunk(
            chunk_index=0,
            content="alpha",
            token_count=1,
            start_char=0,
            end_char=5,
        )
    ]

    save_chunks(
        db,
        document,
        replacement,
        make_embeddings(1),
        EMBEDDING_MODEL,
    )

    # Simulate a later failure in the ingestion workflow.
    db.rollback()

    saved_chunks = db.scalars(
        select(Chunk)
        .where(Chunk.document_id == document.id)
        .order_by(Chunk.chunk_index)
    ).all()

    assert len(saved_chunks) == 2
    assert [chunk.chunk_index for chunk in saved_chunks] == [0, 1]
