
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select, delete
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import Collection, CollectionDocument, Document, User
from app.schemas import (
    CollectionCreate,
    CollectionResponse,
    CollectionDocumentCreate,
    DocumentResponse,
)

router = APIRouter()


class CollectionRename(BaseModel):
    name: str = Field(min_length=1, max_length=255)


def get_user_collection(
    collection_id: UUID,
    db: Session,
    current_user: User,
):
    collection = db.scalar(
        select(Collection).where(
            Collection.id == collection_id,
            Collection.user_id == current_user.id,
        )
    )

    if collection is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Collection not found.",
        )

    return collection


@router.post(
    "",
    response_model=CollectionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_collection(
    collection_data: CollectionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    name = collection_data.name.strip()

    if not name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Collection name cannot be empty.",
        )

    collection = Collection(name=name, user_id=current_user.id)

    db.add(collection)
    db.commit()
    db.refresh(collection)

    return collection


@router.get("", response_model=list[CollectionResponse])
def list_collections(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return db.scalars(
        select(Collection)
        .where(Collection.user_id == current_user.id)
        .order_by(Collection.created_at.desc())
    ).all()


@router.patch(
    "/{collection_id}",
    response_model=CollectionResponse,
)
def rename_collection(
    collection_id: UUID,
    data: CollectionRename,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    collection = get_user_collection(collection_id, db, current_user)
    name = data.name.strip()

    if not name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Collection name cannot be empty.",
        )

    collection.name = name
    db.commit()
    db.refresh(collection)

    return collection


@router.delete("/{collection_id}")
def delete_collection(
    collection_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    collection = get_user_collection(collection_id, db, current_user)

    # Delete the collection's article links first.
    db.execute(
        delete(CollectionDocument).where(
            CollectionDocument.collection_id == collection_id
        )
    )

    db.delete(collection)
    db.commit()

    return {"message": "Collection deleted successfully."}


@router.post(
    "/{collection_id}/documents",
    status_code=status.HTTP_201_CREATED,
)
def add_document_to_collection(
    collection_id: UUID,
    data: CollectionDocumentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_user_collection(collection_id, db, current_user)

    document = db.scalar(
        select(Document).where(
            Document.id == data.document_id,
            Document.user_id == current_user.id,
        )
    )

    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")

    existing_link = db.get(
        CollectionDocument,
        (collection_id, data.document_id),
    )

    if existing_link is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Document is already in this collection.",
        )

    db.add(
        CollectionDocument(
            collection_id=collection_id,
            document_id=data.document_id,
        )
    )
    db.commit()

    return {"message": "Document added to collection."}


@router.get(
    "/{collection_id}/documents",
    response_model=list[DocumentResponse],
)
def list_collection_documents(
    collection_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_user_collection(collection_id, db, current_user)

    return db.scalars(
        select(Document)
        .join(
            CollectionDocument,
            CollectionDocument.document_id == Document.id,
        )
        .where(
            CollectionDocument.collection_id == collection_id,
            Document.user_id == current_user.id,
        )
        .order_by(CollectionDocument.created_at.desc())
    ).all()


@router.delete(
    "/{collection_id}/documents/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_document_from_collection(
    collection_id: UUID,
    document_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    get_user_collection(collection_id, db, current_user)

    link = db.get(
        CollectionDocument,
        (collection_id, document_id),
    )

    if link is None:
        raise HTTPException(
            status_code=404,
            detail="Document is not in this collection.",
        )

    db.delete(link)
    db.commit()
