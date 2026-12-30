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
    fail_stale_documents,
    process_document_background,
)
from app.ingestion.source_detector import detect_source
from app.ingestion.url_utils import validate_url, canonicalize_url
from app.models import Document, User
from app.schemas import DocumentCreate, DocumentResponse
from app.schemas import (
    DocumentCreate,
    DocumentResponse,
    DocumentContentResponse,
)
router = APIRouter()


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
        status="pending" if source_platform in {"web", "youtube"} else "saved",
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
    if source_platform in {"web", "youtube"}:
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

    db.delete(document)
    db.commit()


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
