from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import func, select
from app.schemas import (
    HybridSearchResult,
    KeywordSearchResult,
    SearchResult,
)
from app.database import get_db
from app.dependencies import get_current_user
from app.ingestion.embedder import generate_embeddings
from app.models import Chunk, Document, User
from app.schemas import SearchResult


router = APIRouter()


@router.get("", response_model=list[SearchResult])
def search_documents(
    q: str = Query(min_length=1, max_length=500),
    limit: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = q.strip()

    if not query:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Search query cannot be empty.",
        )

    # Embed the search query using the same model used during ingestion.
    query_embedding = generate_embeddings([query])[0]

    # pgvector cosine distance: smaller distance means a closer match.
    distance = Chunk.embedding.cosine_distance(query_embedding)

    statement = (
        select(Chunk, Document, distance.label("distance"))
        .join(Document, Document.id == Chunk.document_id)
        .where(
            Chunk.user_id == current_user.id,
            Document.user_id == current_user.id,
            Document.status == "ready",
            Chunk.embedding.is_not(None),
        )
        .order_by(distance)
        .limit(limit)
    )

    rows = db.execute(statement).all()

    return [
        SearchResult(
            document_id=document.id,
            title=document.title,
            url=document.original_url,
            chunk_index=chunk.chunk_index,
            snippet=chunk.content,
            similarity=1.0 - float(distance_value),
        )
        for chunk, document, distance_value in rows
    ]

@router.get("/keyword", response_model=list[KeywordSearchResult])
def keyword_search(
    q: str = Query(min_length=1, max_length=500),
    limit: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = q.strip()

    if not query:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Search query cannot be empty.",
        )

    # Convert the user's query into PostgreSQL full-text search format.
    tsquery = func.websearch_to_tsquery("english", query)

    # Calculate how relevant each chunk is to the query.
    relevance = func.ts_rank_cd(Chunk.tsv, tsquery)

    statement = (
        select(Chunk, Document, relevance.label("relevance"))
        .join(Document, Document.id == Chunk.document_id)
        .where(
            Chunk.user_id == current_user.id,
            Document.user_id == current_user.id,
            Document.status == "ready",
            Chunk.tsv.op("@@")(tsquery),
        )
        .order_by(relevance.desc())
        .limit(limit)
    )

    rows = db.execute(statement).all()

    return [
        KeywordSearchResult(
            document_id=document.id,
            title=document.title,
            url=document.original_url,
            chunk_index=chunk.chunk_index,
            snippet=chunk.content,
            relevance=float(score),
        )
        for chunk, document, score in rows
    ]
@router.get("/hybrid", response_model=list[HybridSearchResult])
def hybrid_search(
    q: str = Query(min_length=1, max_length=500),
    limit: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = q.strip()

    if not query:
        raise HTTPException(
            status_code=400,
            detail="Search query cannot be empty.",
        )

    candidate_limit = min(limit * 3, 50)
    k = 60

    # 1. Semantic retrieval
    query_embedding = generate_embeddings([query])[0]
    distance = Chunk.embedding.cosine_distance(query_embedding)

    semantic_statement = (
        select(Chunk, Document)
        .join(Document, Document.id == Chunk.document_id)
        .where(
            Chunk.user_id == current_user.id,
            Document.user_id == current_user.id,
            Document.status == "ready",
            Chunk.embedding.is_not(None),
        )
        .order_by(distance)
        .limit(candidate_limit)
    )

    semantic_rows = db.execute(semantic_statement).all()

    # 2. Keyword retrieval
    tsquery = func.websearch_to_tsquery("english", query)
    relevance = func.ts_rank_cd(Chunk.tsv, tsquery)

    keyword_statement = (
        select(Chunk, Document)
        .join(Document, Document.id == Chunk.document_id)
        .where(
            Chunk.user_id == current_user.id,
            Document.user_id == current_user.id,
            Document.status == "ready",
            Chunk.tsv.op("@@")(tsquery),
        )
        .order_by(relevance.desc())
        .limit(candidate_limit)
    )

    keyword_rows = db.execute(keyword_statement).all()

    # 3. Reciprocal Rank Fusion
    fused_results = {}

    for rank, (chunk, document) in enumerate(semantic_rows, start=1):
        chunk_id = chunk.id

        if chunk_id not in fused_results:
            fused_results[chunk_id] = {
                "chunk": chunk,
                "document": document,
                "score": 0.0,
            }

        fused_results[chunk_id]["score"] += 1 / (k + rank)

    for rank, (chunk, document) in enumerate(keyword_rows, start=1):
        chunk_id = chunk.id

        if chunk_id not in fused_results:
            fused_results[chunk_id] = {
                "chunk": chunk,
                "document": document,
                "score": 0.0,
            }

        fused_results[chunk_id]["score"] += 1 / (k + rank)

    # 4. Sort by combined relevance
    ranked_results = sorted(
        fused_results.values(),
        key=lambda item: item["score"],
        reverse=True,
    )

    return [
        HybridSearchResult(
            document_id=item["document"].id,
            title=item["document"].title,
            url=item["document"].original_url,
            chunk_index=item["chunk"].chunk_index,
            snippet=item["chunk"].content,
            rrf_score=item["score"],
        )
        for item in ranked_results[:limit]
    ]
