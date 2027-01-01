from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    status,
)
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from uuid import UUID

from app.database import get_db
from app.dependencies import get_current_user
from app.ingestion.service import (
    EXTRACTORS,
    fail_stale_documents,
    process_document_background,
)
from app.ingestion.source_detector import detect_source
from app.ingestion.url_utils import validate_url, canonicalize_url
from app.models import Document, User
from app.schemas import DocumentCreate, DocumentResponse, InstagramCapture
from app.schemas import (
    DocumentCreate,
    DocumentResponse,
    DocumentContentResponse,
)
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import File, Form, UploadFile

from app.ingestion.audio_storage import (
    AUDIO_STORAGE_DIR,
    audio_path,
    delete_audio_file,
)

router = APIRouter()
MAX_AUDIO_UPLOAD_BYTES = 100 * 1024 * 1024

ALLOWED_AUDIO_EXTENSIONS = {
    ".mp3",
    ".wav",
    ".m4a",
    ".mp4",
    ".webm",
    ".ogg",
    ".flac",
}

@router.post(
    "",
    response_model=DocumentResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def create_document(
    document_data: DocumentCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # 1. Clean up the submitted URL.
    submitted_url = document_data.url.strip()

    # 2. Validate the URL before storing or fetching it.
    try:
        validate_url(submitted_url)
        canonical_url = canonicalize_url(submitted_url)
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        )

    # 3. Identify the source before deciding whether to extract article text.
    source_platform, content_type = detect_source(submitted_url)

    # 4. Check whether this user already saved this URL.
    existing_document = db.scalar(
        select(Document).where(
            Document.user_id == current_user.id,
            Document.canonical_url == canonical_url,
        )
    )

    if existing_document is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You have already saved this URL.",
        )

    # 5. Create the saved item. Platform links stay saved until an adapter
    #    for extracting their metadata or content is available.
    document = Document(
        user_id=current_user.id,
        original_url=submitted_url,
        canonical_url=canonical_url,
        source_platform=source_platform,
        content_type=content_type,
        status="pending" if source_platform in EXTRACTORS else "saved",
    )

    db.add(document)

    try:
        db.commit()
        db.refresh(document)
    except IntegrityError:
        # Handles two simultaneous requests trying to save the same URL.
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You have already saved this URL.",
        )

    # 6. Web articles and YouTube videos enter the ingestion pipeline.
    if source_platform in EXTRACTORS:
        background_tasks.add_task(
            process_document_background,
            document.id,
            current_user.id,
        )
    return document


@router.post(
    "/capture-instagram",
    response_model=DocumentResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def capture_instagram(
    background_tasks: BackgroundTasks,
    url: str = Form(...),
    title: str = Form("Instagram Reel"),
    text: str = Form(...),
    author: str = Form(""),
    audio: UploadFile | None = File(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    submitted_url = url.strip()
    captured_text = text.strip()

    if not captured_text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No accessible Instagram caption was captured.",
        )
    if len(captured_text) > 25000:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Captured Instagram text is too long.",
        )

    try:
        validate_url(submitted_url)
        canonical_url = canonicalize_url(submitted_url)
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        ) from error

    source_platform, content_type = detect_source(submitted_url)
    if source_platform != "instagram":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only Instagram URLs can use this capture endpoint.",
        )

    storage_key = None
    audio_size = 0
    if audio and audio.filename:
        extension = Path(audio.filename).suffix.lower()
        if extension not in ALLOWED_AUDIO_EXTENSIONS:
            await audio.close()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unsupported Reel audio format.",
            )

        storage_key = f"{uuid4()}{extension}"
        path = audio_path(storage_key)
        AUDIO_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
        try:
            with path.open("wb") as destination:
                while True:
                    chunk = await audio.read(1024 * 1024)
                    if not chunk:
                        break
                    audio_size += len(chunk)
                    if audio_size > MAX_AUDIO_UPLOAD_BYTES:
                        raise HTTPException(
                            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            detail="Reel audio exceeds the 100 MB limit.",
                        )
                    destination.write(chunk)
            if audio_size == 0:
                delete_audio_file(storage_key)
                storage_key = None
        except Exception:
            delete_audio_file(storage_key)
            raise
        finally:
            await audio.close()

    try:
        existing = db.scalar(
            select(Document).where(
                Document.user_id == current_user.id,
                Document.canonical_url == canonical_url,
            )
        )
        metadata = {
            "captured_text": captured_text,
            "captured_title": title[:500],
            "instagram_author": author[:200] if author else None,
            "capture_method": "instagram_browser_capture",
        }
        if storage_key:
            metadata["audio_storage_key"] = storage_key
            metadata["audio_size_bytes"] = audio_size

        if existing is not None:
            if existing.source_platform != "instagram":
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="You have already saved this URL.",
                )
            if existing.status in {"pending", "processing"}:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="This Instagram post is already being processed. Try again when processing finishes.",
                )

            old_storage_key = (existing.source_metadata or {}).get("audio_storage_key")
            updated_metadata = {
                **(existing.source_metadata or {}),
                **metadata,
            }
            if not storage_key:
                updated_metadata.pop("audio_storage_key", None)
                updated_metadata.pop("audio_size_bytes", None)

            existing.title = title[:500] or existing.title or "Instagram Reel"
            existing.source_metadata = updated_metadata
            existing.status = "pending"
            existing.error_code = None
            existing.error_message = None
            db.commit()
            db.refresh(existing)

            if old_storage_key and old_storage_key != storage_key:
                delete_audio_file(old_storage_key)

            background_tasks.add_task(
                process_document_background,
                existing.id,
                current_user.id,
            )
            return existing

        document = Document(
            user_id=current_user.id,
            original_url=submitted_url,
            canonical_url=canonical_url,
            source_platform="instagram",
            content_type=content_type,
            title=title[:500] or "Instagram Reel",
            status="pending",
            source_metadata=metadata,
        )
        db.add(document)
        db.commit()
        db.refresh(document)
    except Exception as error:
        db.rollback()
        delete_audio_file(storage_key)
        if isinstance(error, IntegrityError):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="You have already saved this Instagram post.",
            ) from error
        raise

    background_tasks.add_task(
        process_document_background,
        document.id,
        current_user.id,
    )
    return document

@router.post(
    "/upload-audio",
    response_model=DocumentResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_audio(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    filename = Path(file.filename or "audio").name
    extension = Path(filename).suffix.lower()

    if extension not in ALLOWED_AUDIO_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported audio format.",
        )

    audio_id = uuid4()
    storage_key = f"{audio_id}{extension}"
    path = audio_path(storage_key)

    AUDIO_STORAGE_DIR.mkdir(parents=True, exist_ok=True)

    total_size = 0

    try:
        with path.open("wb") as destination:
            while True:
                chunk = await file.read(1024 * 1024)

                if not chunk:
                    break

                total_size += len(chunk)

                if total_size > MAX_AUDIO_UPLOAD_BYTES:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail="Audio file exceeds the 100 MB limit.",
                    )

                destination.write(chunk)

        if total_size == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded audio file is empty.",
            )

        document = Document(
            user_id=current_user.id,
            original_url=f"audio://{audio_id}",
            canonical_url=f"audio://{audio_id}",
            source_platform="audio",
            content_type="audio",
            status="pending",
            source_metadata={
                "audio_storage_key": storage_key,
                "original_filename": filename,
                "file_size_bytes": total_size,
            },
        )

        db.add(document)
        db.commit()
        db.refresh(document)

    except HTTPException:
        db.rollback()
        path.unlink(missing_ok=True)
        raise

    except IntegrityError:
        db.rollback()
        path.unlink(missing_ok=True)

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Could not save this audio file.",
        )

    except Exception:
        db.rollback()
        path.unlink(missing_ok=True)
        raise

    finally:
        await file.close()

    background_tasks.add_task(
        process_document_background,
        document.id,
        current_user.id,
    )

    return document
@router.get(
    "",
    response_model=list[DocumentResponse],
)
def list_documents(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    fail_stale_documents(db, current_user.id)

    documents = db.scalars(
        select(Document)
        .where(Document.user_id == current_user.id)
        .order_by(Document.created_at.desc())
    ).all()

    return documents
@router.post(
    "/{document_id}/reprocess",
    response_model=DocumentResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def reprocess_document(
    document_id: UUID,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    fail_stale_documents(db, current_user.id)

    document = db.scalar(
        select(Document)
        .where(
            Document.id == document_id,
            Document.user_id == current_user.id,
        )
        .with_for_update()
    )

    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )

    if document.status not in {"ready", "failed"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only ready or failed documents can be reprocessed.",
        )

    document.status = "pending"
    db.commit()
    db.refresh(document)

    background_tasks.add_task(
        process_document_background,
        document.id,
        current_user.id,
    )

    return document
@router.get(
    "/{document_id}",
    response_model=DocumentResponse,
)
def get_document(
    document_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    document = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.user_id == current_user.id,
        )
    )
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )
    return document

@router.delete(
    "/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_document(
    document_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    document = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.user_id == current_user.id,
        )
    )

    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )
    audio_storage_key = (
        (document.source_metadata or {}).get("audio_storage_key")
    )
    db.delete(document)
    db.commit()
    delete_audio_file(audio_storage_key)


@router.get(
    "/{document_id}/content",
    response_model=DocumentContentResponse,
)
def get_document_content(
    document_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    document = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.user_id == current_user.id,
        )
    )

    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )

    return document
