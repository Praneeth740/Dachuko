import math

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import Chunk, Document
from app.ingestion.chunker import TextChunk
from app.ingestion.content import MODALITIES, READABLE_MODALITIES

EMBEDDING_DIMENSION = 384


class PersistenceError(ValueError):
    """Raised when chunk data cannot safely be persisted."""


def save_chunks(
    db: Session,
    document: Document,
    chunks: list[TextChunk],
    embeddings: list[list[float]],
    embedding_model: str,
) -> None:
    """
    Replace all stored chunks for a document.

    The caller owns the transaction and must commit or roll back.
    This function only flushes the changes to the current transaction.
    """

    # 1. Check that the document exists and belongs to the expected owner.
    stored_document = db.scalar(
        select(Document).where(
            Document.id == document.id,
            Document.user_id == document.user_id,
        )
    )

    if stored_document is None:
        raise PersistenceError(
            "Document does not exist or does not belong to this user."
        )

    content = stored_document.content

    if not embedding_model.strip():
        raise PersistenceError("Embedding model name cannot be empty.")

    # 2. Validate the number of chunks and embeddings.
    if not chunks:
        raise PersistenceError("Cannot persist an empty chunk list.")

    if len(chunks) != len(embeddings):
        raise PersistenceError(
            "Number of chunks and embeddings must match."
        )

    # 3. Validate every chunk and its corresponding vector.
    for expected_index, (chunk, embedding) in enumerate(
        zip(chunks, embeddings)
    ):
        if chunk.chunk_index != expected_index:
            raise PersistenceError(
                "Chunk indices must be sequential starting from zero."
            )

        if not chunk.content.strip():
            raise PersistenceError(
                f"Chunk {expected_index} has empty content."
            )

        if chunk.token_count <= 0:
            raise PersistenceError(
                f"Chunk {expected_index} has an invalid token count."
            )

        if chunk.modality not in MODALITIES:
            raise PersistenceError(
                f"Chunk {expected_index} has an unknown modality."
            )

        if chunk.modality not in READABLE_MODALITIES:
            if chunk.start_char is not None or chunk.end_char is not None:
                raise PersistenceError(
                    f"Chunk {expected_index} is derived text and "
                    "cannot have character offsets."
                )
        else:
            if not content:
                raise PersistenceError("Document has no extracted content.")

            if (
                chunk.start_char is None
                or chunk.end_char is None
                or chunk.start_char < 0
                or chunk.end_char <= chunk.start_char
            ):
                raise PersistenceError(
                    f"Chunk {expected_index} has invalid character offsets."
                )

            if chunk.end_char > len(content):
                raise PersistenceError(
                    f"Chunk {expected_index} extends beyond document content."
                )

            if content[chunk.start_char:chunk.end_char] != chunk.content:
                raise PersistenceError(
                    f"Chunk {expected_index} does not match its source offsets."
                )

        if len(embedding) != EMBEDDING_DIMENSION:
            raise PersistenceError(
                f"Embedding {expected_index} must have "
                f"{EMBEDDING_DIMENSION} dimensions."
            )

        if not all(math.isfinite(float(value)) for value in embedding):
            raise PersistenceError(
                f"Embedding {expected_index} contains a non-finite value."
            )

    # 4. Remove previously stored chunks for this document and owner.
    db.execute(
        delete(Chunk).where(
            Chunk.document_id == stored_document.id,
            Chunk.user_id == stored_document.user_id,
        )
    )

    # 5. Build new database rows.
    new_chunks = []

    for chunk, embedding in zip(chunks, embeddings):
        new_chunks.append(
            Chunk(
                document_id=stored_document.id,
                user_id=stored_document.user_id,
                chunk_index=chunk.chunk_index,
                content=chunk.content,
                token_count=chunk.token_count,
                start_char=chunk.start_char,
                end_char=chunk.end_char,
                start_seconds=chunk.start_seconds,
                end_seconds=chunk.end_seconds,
                modality=chunk.modality,
                extraction_method=chunk.extraction_method,
                source_metadata=chunk.source_metadata,
                embedding=[float(value) for value in embedding],
                embedding_model=embedding_model,
            )
        )

    db.add_all(new_chunks)

    # 6. Send the changes to PostgreSQL without committing.
    db.flush()
