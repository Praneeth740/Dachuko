from app.database import SessionLocal
import asyncio
import hashlib
import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import SessionLocal

from app.ingestion.chunker import chunk_text
from app.ingestion.embedder import MODEL_NAME, generate_embeddings
from app.ingestion.extractor import ExtractionError, extract_article
from app.ingestion.fetcher import FetchError, fetch_page
from app.ingestion.persistence import PersistenceError, save_chunks
from app.ingestion.tokenizer import count_tokens
from app.models import Document


logger = logging.getLogger(__name__)


def mark_failed(
    db: Session,
    document_id,
    user_id,
    error_code: str,
    error_message: str,
) -> Document:
    """
    Roll back unfinished work and record the failure separately.
    """

    db.rollback()

    document = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.user_id == user_id,
        )
    )

    if document is None:
        raise ValueError("Document no longer exists.")

    document.status = "failed"
    document.error_code = error_code
    document.error_message = error_message
    document.processing_started_at = None

    db.commit()

    return document


async def process_document(
    db: Session,
    document: Document,
) -> Document:
    """
    Fetch, extract, chunk, embed and persist one document.

    The caller owns the SQLAlchemy session.
    """

    document_id = document.id
    user_id = document.user_id

    # 1. Mark the document as processing.
    document.status = "processing"
    document.attempts += 1
    document.processing_started_at = datetime.now(timezone.utc)
    document.error_code = None
    document.error_message = None

    db.commit()

    try:
        # 2. Fetch the webpage asynchronously.
        fetched_page = await fetch_page(document.original_url)

        # 3. Extract readable article content.
        article = await asyncio.to_thread(
            extract_article,
            fetched_page.html,
            fetched_page.url,
        )

        # 4. Split the article using the actual model tokenizer.
        chunks = await asyncio.to_thread(
            chunk_text,
            article.content,
            token_counter=count_tokens,
        )

        if not chunks:
            raise ExtractionError(
                "The extracted article could not be divided into chunks."
            )

        # 5. Generate embeddings outside the async event-loop thread.
        embeddings = await asyncio.to_thread(
            generate_embeddings,
            [chunk.content for chunk in chunks],
        )

        # 6. Update document content and metadata.
        document.title = article.title
        document.content = article.content
        document.content_hash = hashlib.sha256(
            article.content.encode("utf-8")
        ).hexdigest()

        # 7. Replace old chunks and store the new vectors.
        save_chunks(
            db,
            document,
            chunks,
            embeddings,
            MODEL_NAME,
        )

        # 8. Mark the document ready in the same transaction.
        document.status = "ready"
        document.error_code = None
        document.error_message = None
        document.processing_started_at = None

        db.commit()
        db.refresh(document)

        return document

    except FetchError as error:
        return mark_failed(
            db,
            document_id,
            user_id,
            error.code,
            error.message,
        )

    except ExtractionError as error:
        return mark_failed(
            db,
            document_id,
            user_id,
            "EXTRACTION_FAILED",
            str(error),
        )

    except PersistenceError as error:
        return mark_failed(
            db,
            document_id,
            user_id,
            "PERSISTENCE_FAILED",
            str(error),
        )

    except Exception:
        logger.exception(
            "Unexpected ingestion failure for document %s",
            document_id,
        )

        return mark_failed(
            db,
            document_id,
            user_id,
            "PROCESSING_FAILED",
            "An unexpected error occurred while processing the document.",
        )
async def process_document_background(
    document_id,
    user_id,
) -> None:
    db = SessionLocal()

    logger.info(
        "BACKGROUND TASK STARTED: document=%s",
        document_id,
    )

    try:
        document = db.scalar(
            select(Document).where(
                Document.id == document_id,
                Document.user_id == user_id,
            )
        )

        if document is None:
            logger.warning(
                "Document %s no longer exists or ownership changed.",
                document_id,
            )
            return

        result = await process_document(db, document)

        logger.info(
            "BACKGROUND TASK FINISHED: document=%s status=%s",
            document_id,
            result.status,
        )

    except Exception:
        db.rollback()
        logger.exception(
            "Background ingestion failed for document %s",
            document_id,
        )

    finally:
        db.close()

