import asyncio
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.database import SessionLocal

from app.ingestion.content import ExtractedContent, Segment, build_content
from app.ingestion.embedder import MODEL_NAME, generate_embeddings
from app.ingestion.extractor import ExtractionError, extract_article
from app.ingestion.fetcher import FetchError, fetch_page
from app.ingestion.persistence import PersistenceError, save_chunks
from app.ingestion.tokenizer import count_tokens
from app.ingestion.youtube_transcript import (
    TranscriptUnavailableError,
    fetch_youtube_transcript,
    fetch_youtube_title,
)
from app.ingestion.audio_storage import audio_path, delete_audio_file
from app.ingestion.audio_transcriber import transcribe_audio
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


async def extract_web(document: Document) -> ExtractedContent:
    fetched_page = await fetch_page(document.original_url)
    article = await asyncio.to_thread(
        extract_article,
        fetched_page.html,
        fetched_page.url,
    )

    return ExtractedContent(
        title=article.title,
        segments=[Segment(article.content, "article_text", "trafilatura")],
    )


async def extract_youtube(document: Document) -> ExtractedContent:
    video = await asyncio.to_thread(
        fetch_youtube_transcript,
        document.original_url,
    )
    title = await asyncio.to_thread(
        fetch_youtube_title,
        document.original_url,
    )
    provenance = {
        "language": video.language,
        "is_generated": video.is_generated,
    }

    return ExtractedContent(
        title=title or document.title or f"YouTube video {video.video_id}",
        segments=[
            Segment(
                segment.text,
                "transcript",
                "youtube_transcript_api",
                segment.start,
                segment.end,
                provenance,
            )
            for segment in video.segments
        ],
        source_metadata={
            "video_id": video.video_id,
            "transcript_language": video.language,
            "transcript_is_generated": video.is_generated,
        },
    )


async def extract_instagram(document: Document) -> ExtractedContent:
    metadata = document.source_metadata or {}
    captured_text = metadata.get("captured_text", "").strip()

    if not captured_text:
        raise ExtractionError(
            "No accessible caption or text was captured from this Instagram page."
        )

    author = metadata.get("instagram_author")

    segments = [
        Segment(
            text=captured_text,
            modality="post_text",
            method="instagram_browser_capture",
            metadata={"author": author} if author else {},
        )
    ]
    storage_key = metadata.get("audio_storage_key")
    transcription_status = "not_available"

    if storage_key:
        try:
            transcript = await asyncio.to_thread(
                transcribe_audio,
                audio_path(storage_key),
            )
            provenance = {
                "language": transcript.language,
                "model": transcript.model,
            }
            segments.extend(
                Segment(
                    text=item.text,
                    modality="transcript",
                    method="faster_whisper",
                    start_seconds=item.start,
                    end_seconds=item.end,
                    metadata=provenance,
                )
                for item in transcript.segments
            )
            transcription_status = "completed"
        except Exception:
            logger.exception(
                "Instagram audio transcription failed for document %s",
                document.id,
            )
            transcription_status = "failed"
        finally:
            delete_audio_file(storage_key)

    return ExtractedContent(
        title=metadata.get("captured_title") or document.title or "Instagram Reel",
        segments=segments,
        source_metadata={
            "capture_method": "instagram_browser_capture",
            "instagram_author": author,
            "audio_transcription_status": transcription_status,
            "transcription_method": (
                "faster_whisper" if transcription_status == "completed" else None
            ),
        },
    )

async def extract_audio(document: Document) -> ExtractedContent:
    metadata = document.source_metadata or {}
    storage_key = metadata.get("audio_storage_key")

    if not storage_key:
        raise ExtractionError("Audio file reference is missing.")

    try:
        path = audio_path(storage_key)

        transcript = await asyncio.to_thread(
            transcribe_audio,
            path,
        )

    except Exception as error:
        logger.exception(
            "Audio transcription failed for document %s",
            document.id,
        )

        raise ExtractionError(
            "We couldn't transcribe this audio file. "
            "Check its format and try again."
        ) from error

    provenance = {
        "language": transcript.language,
        "model": transcript.model,
    }

    return ExtractedContent(
        title=metadata.get("original_filename") or "Audio recording",
        segments=[
            Segment(
                text=segment.text,
                modality="transcript",
                method="faster_whisper",
                start_seconds=segment.start,
                end_seconds=segment.end,
                metadata=provenance,
            )
            for segment in transcript.segments
        ],
        source_metadata={
            "transcription_method": "faster_whisper",
            "transcription_language": transcript.language,
            "transcription_model": transcript.model,
        },
    )

# The platforms we can extract. Others are only saved as links.
# Each extractor returns ExtractedContent; everything after that is shared.
EXTRACTORS = {
    "web": extract_web,
    "youtube": extract_youtube,
    "audio": extract_audio,
    "instagram": extract_instagram,
}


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
        extract = EXTRACTORS.get(document.source_platform, extract_web)
        if extract is None:
            raise ExtractionError(
            f"Unsupported source platform: {document.source_platform}"
        )

        extracted = await extract(document)

        # 3. Turn the segments into readable content and chunks.
        built = await asyncio.to_thread(
            build_content,
            extracted.segments,
            count_tokens,
        )
        chunks = built.chunks

        if not chunks:
            raise ExtractionError(
                "The extracted content could not be divided into chunks."
            )

        # 4. Generate embeddings outside the async event-loop thread.
        embeddings = await asyncio.to_thread(
            generate_embeddings,
            [chunk.content for chunk in chunks],
        )

        # 5. Update document content and metadata.
        document.title = extracted.title
        document.content = built.content
        document.content_hash = built.content_hash
        merged_metadata = {
            **(document.source_metadata or {}),
            **extracted.source_metadata,
        }
        if document.source_platform == "instagram":
            merged_metadata.pop("audio_storage_key", None)
        document.source_metadata = merged_metadata

        # 6. Replace old chunks and store the new vectors.
        save_chunks(
            db,
            document,
            chunks,
            embeddings,
            MODEL_NAME,
        )

        # 7. Mark the document ready in the same transaction.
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

