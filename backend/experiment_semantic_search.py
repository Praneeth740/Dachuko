from sqlalchemy import select

from app.database import SessionLocal
from app.models import Chunk, Document, User
from app.ingestion.embedder import generate_embeddings


QUERY = "How does Linux avoid copying all memory when creating a child process?"
USER_EMAIL = "test@example.com"


def main():
    query_embedding = generate_embeddings([QUERY])[0]

    print(f"\nSearch query: {QUERY}")
    print(f"Embedding dimensions: {len(query_embedding)}")

    db = SessionLocal()

    try:
        distance = Chunk.embedding.cosine_distance(
            query_embedding
        ).label("distance")

        statement = (
            select(Chunk, Document, distance)
            .join(Document, Chunk.document_id == Document.id)
            .join(User, Document.user_id == User.id)
            .where(
                User.email == USER_EMAIL,
                Chunk.embedding.is_not(None),
            )
            .order_by(distance)
            .limit(5)
        )

        results = db.execute(statement).all()

        print("\n===== TOP 5 SEMANTICALLY SIMILAR CHUNKS =====\n")

        for rank, (chunk, document, distance_value) in enumerate(
            results, start=1
        ):
            similarity = 1 - distance_value

            print(f"Rank: {rank}")
            print(f"Document: {document.title}")
            print(f"Chunk index: {chunk.chunk_index}")
            print(f"Cosine distance: {distance_value:.6f}")
            print(f"Cosine similarity: {similarity:.6f}")
            print(f"Passage:\n{chunk.content[:600]}")
            print("-" * 80)

        if not results:
            print("No matching chunks found.")

    finally:
        db.close()


if __name__ == "__main__":
    main()
