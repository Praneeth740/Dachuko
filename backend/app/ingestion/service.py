import asyncio
import hashlib
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.database import SessionLocal

from app.ingestion.chunker import chunk_text
from app.ingestion.embedder import MODEL_NAME, generate_embeddings
from app.ingestion.extractor import ExtractionError, extract_article
from app.ingestion.fetcher import FetchError, fetch_page
from app.ingestion.persistence import PersistenceError, save_chunks
from app.ingestion.tokenizer import count_tokens
from app.ingestion.youtube_transcript import (
    TranscriptUnavailableError,
    fetch_youtube_transcript,
    fetch_youtube_title,
    chunk_transcript,
)
from app.models import Document


logger = logging.getLogger(__name__)


# Background tasks live in the API process, so a restart loses them.
# A running job touches updated_at; silence means the job is gone.
HEARTBEAT_SECONDS = 30
STALE_JOB_AFTER = timedelta(minutes=5)


def fail_stale_documents(db: Session, user_id) -> None:
    """Mark abandoned jobs as failed so that the user can retry them."""

    db.execute(
        update(Document)
        .where(
            Document.user_id == user_id,
            Document.status.in_(["pending", "processing"]),
            Document.updated_at < func.now() - STALE_JOB_AFTER,
        )
        .values(
            status="failed",
            error_code="PROCESSING_INTERRUPTED",
            error_message="Processing was interrupted. Please retry.",
            processing_started_at=None,
        )
    )
    db.commit()


def record_heartbeat(document_id, user_id) -> None:
    with SessionLocal() as db:
        db.execute(
            update(Document)
            .where(
                Document.id == document_id,
                Document.user_id == user_id,
                Document.status.in_(["pending", "processing"]),
            )
            .values(updated_at=func.now())
        )
        db.commit()


async def keep_alive(document_id, user_id) -> None:
    """Record heartbeats until cancelled."""

    while True:
        await asyncio.sleep(HEARTBEAT_SECONDS)

        try:
            await asyncio.to_thread(record_heartbeat, document_id, user_id)
        except Exception:
            logger.exception("Heartbeat failed for document %s", document_id)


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
        # 2. Extract content according to the source platform.
        if document.source_platform == "youtube":
            video = await asyncio.to_thread(
                fetch_youtube_transcript,
                document.original_url,
            )
            content = video.content
            title = await asyncio.to_thread(
                fetch_youtube_title,
                document.original_url,
            )
            title = title or document.title or f"YouTube video {video.video_id}"

            chunks = await asyncio.to_thread(
                chunk_transcript,
                video.segments,
                count_tokens,
            )
            document.source_metadata = {
                **(document.source_metadata or {}),
                "video_id": video.video_id,
                "transcript_language": video.language,
                "transcript_is_generated": video.is_generated,
            }
        else:
            fetched_page = await fetch_page(document.original_url)
            article = await asyncio.to_thread(
                extract_article,
                fetched_page.html,
                fetched_page.url,
            )
            content = article.content
            title = article.title
            chunks = await asyncio.to_thread(
                chunk_text,
                content,
                token_counter=count_tokens,
            )

        if not chunks:
            raise ExtractionError(
                "The extracted content could not be divided into chunks."
            )

        # 5. Generate embeddings outside the async event-loop thread.
        embeddings = await asyncio.to_thread(
            generate_embeddings,
            [chunk.content for chunk in chunks],
        )

        # 6. Update document content and metadata.
        document.title = title
        document.content = content
        document.content_hash = hashlib.sha256(
            content.encode("utf-8")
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

    except TranscriptUnavailableError as error:
        return mark_failed(
            db,
            document_id,
            user_id,
            error.code,
            str(error),
        )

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
    heartbeat = asyncio.create_task(keep_alive(document_id, user_id))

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
        heartbeat.cancel()
        await asyncio.gather(heartbeat, return_exceptions=True)

