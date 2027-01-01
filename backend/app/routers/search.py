
from fastapi import APIRouter, Depends, HTTPException, Query, status
from urllib.parse import urlparse, parse_qsl, urlencode, urlunparse
from sqlalchemy.orm import Session
from sqlalchemy import func, select
from uuid import UUID

from app.schemas import DocumentSearchResult, DocumentMatchResult
from app.database import get_db
from app.dependencies import get_current_user
from app.ingestion.embedder import generate_embeddings
from app.models import Chunk, Document, User


router = APIRouter()


def make_timestamp_url(document: Document, seconds: float | None) -> str | None:
    # "?t=" is YouTube's format; other platforms must not get a made-up link.
    if seconds is None or document.source_platform != "youtube":
        return None

    url = document.original_url

    parsed = urlparse(url)
    query = dict(parse_qsl(parsed.query))
    query["t"] = f"{max(0, int(seconds))}s"

    return urlunparse(parsed._replace(query=urlencode(query)))


def retrieve_fused_chunks(query, db, current_user, candidate_limit, document_id=None):
    k = 60
    semantic_distance_cutoff = 0.80

    filters = [
        Chunk.user_id == current_user.id,
        Document.user_id == current_user.id,
        Document.status == "ready",
    ]

    if document_id is not None:
        filters.append(Document.id == document_id)

    query_embedding = generate_embeddings([query])[0]

    distance = Chunk.embedding.cosine_distance(query_embedding)

    # 1. Semantic retrieval
    semantic_statement = (
        select(Chunk, Document, distance.label("distance"))
        .join(Document, Document.id == Chunk.document_id)
        .where(
            *filters,
            Chunk.embedding.is_not(None),
        )
        .order_by(distance)
        .limit(candidate_limit)
    )

    semantic_candidates = db.execute(semantic_statement).all()

    # Remove weak semantic matches BEFORE ranking.
    semantic_rows = [
        (chunk, document)
        for chunk, document, chunk_distance in semantic_candidates
        if chunk_distance is not None
        and chunk_distance <= semantic_distance_cutoff
    ]

    # 2. Keyword retrieval
    tsquery = func.websearch_to_tsquery("english", query)
    relevance = func.ts_rank_cd(Chunk.tsv, tsquery)

    keyword_statement = (
        select(Chunk, Document)
        .join(Document, Document.id == Chunk.document_id)
        .where(
            *filters,
            Chunk.tsv.op("@@")(tsquery),
        )
        .order_by(relevance.desc())
        .limit(candidate_limit)
    )

    keyword_rows = db.execute(keyword_statement).all()

    # 3. Reciprocal Rank Fusion
    fused = {}

    for rank, (chunk, document) in enumerate(semantic_rows, start=1):
        fused[chunk.id] = {
            "chunk": chunk,
            "document": document,
            "score": 1 / (k + rank),
        }

    for rank, (chunk, document) in enumerate(keyword_rows, start=1):
        if chunk.id not in fused:
            fused[chunk.id] = {
                "chunk": chunk,
                "document": document,
                "score": 0.0,
            }

        fused[chunk.id]["score"] += 1 / (k + rank)

    return sorted(
        fused.values(),
        key=lambda item: item["score"],
        reverse=True,
    )


@router.get(
    "/hybrid",
    response_model=list[DocumentSearchResult],
)
def hybrid_search(
    q: str = Query(min_length=1, max_length=500),
    limit: int = Query(default=4, ge=1, le=20),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = q.strip()

    if not query:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Search query cannot be empty.",
        )

    # Retrieve a larger candidate pool so that multiple chunks
    # from one document do not crowd out other documents.
    candidate_limit = min(max(limit * 15, 60), 300)

    ranked_chunks = retrieve_fused_chunks(
        query=query,
        db=db,
        current_user=current_user,
        candidate_limit=candidate_limit,
    )

    # 4. Group matching chunks by document.
    documents = {}

    for item in ranked_chunks:
        document = item["document"]
        document_id = document.id

        if document_id not in documents:
            documents[document_id] = {
                "document": document,
                "chunks": [],
            }

        documents[document_id]["chunks"].append(item)

    # 5. Calculate document-level relevance.
    ranked_documents = []

    for group in documents.values():
        matches = group["chunks"]
        scores = [item["score"] for item in matches]

        # Strongest match matters most.
        # Additional independent matching passages provide
        # supporting evidence without dominating the ranking.
        document_score = scores[0]

        if len(scores) > 1:
            document_score += 0.20 * scores[1]

        if len(scores) > 2:
            document_score += 0.10 * scores[2]

        ranked_documents.append({
            "document": group["document"],
            "best_match": matches[0],
            "matched_passages_count": len(matches),
            "score": document_score,
        })

    ranked_documents.sort(
        key=lambda item: item["score"],
        reverse=True,
    )

    # 6. Return one result per document.
    results = []

    for item in ranked_documents[:limit]:
        document = item["document"]
        best_chunk = item["best_match"]["chunk"]

        results.append(
            DocumentSearchResult(
                document_id=document.id,
                title=document.title,
                url=document.original_url,
                source_platform=document.source_platform,
                content_type=document.content_type,
                rrf_score=item["score"],
                matched_passages_count=item["matched_passages_count"],
                best_match_snippet=best_chunk.content,
                best_match_start_seconds=best_chunk.start_seconds,
                timestamp_url=make_timestamp_url(
                    document,
                    best_chunk.start_seconds,
                ),
                best_match_modality=best_chunk.modality,
                best_match_extraction_method=best_chunk.extraction_method,
            )
        )

    return results


@router.get(
    "/documents/{document_id}/matches",
    response_model=list[DocumentMatchResult],
)
def search_document_matches(
    document_id: UUID,
    q: str = Query(min_length=1, max_length=500),
    limit: int = Query(default=10, ge=1, le=30),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = q.strip()

    if not query:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Search query cannot be empty.",
        )

    # Verify that this document belongs to the current user.
    document = db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.user_id == current_user.id,
            Document.status == "ready",
        )
    )

    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found or not ready.",
        )

    ranked_chunks = retrieve_fused_chunks(
        query=query,
        db=db,
        current_user=current_user,
        candidate_limit=100,
        document_id=document_id,
    )

    return [
        DocumentMatchResult(
            document_id=document.id,
            title=document.title,
            url=document.original_url,
            chunk_index=item["chunk"].chunk_index,
            snippet=item["chunk"].content,
            rrf_score=item["score"],
            start_seconds=item["chunk"].start_seconds,
            end_seconds=item["chunk"].end_seconds,
            timestamp_url=make_timestamp_url(
                document,
                item["chunk"].start_seconds,
            ),
            modality=item["chunk"].modality,
            extraction_method=item["chunk"].extraction_method,
        )
        for item in ranked_chunks[:limit]
    ]
