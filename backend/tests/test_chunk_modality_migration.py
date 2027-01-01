"""Upgrades rows written in the old schema, then downgrades again.

Postgres DDL is transactional, so everything here is rolled back.
"""

import importlib.util
from pathlib import Path
from uuid import uuid4

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import text

from app.database import engine


MIGRATION = (
    Path(__file__).parents[1]
    / "migrations/versions/f4b2d8a61c35_add_chunk_modality_and_provenance.py"
)


def test_existing_chunks_are_backfilled_and_preserved():
    spec = importlib.util.spec_from_file_location("modality_migration", MIGRATION)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    user, web, video = uuid4(), uuid4(), uuid4()

    with engine.connect() as db:
        transaction = db.begin()

        with Operations.context(MigrationContext.configure(db)):
            migration.downgrade()  # back to the old schema

            db.execute(
                text("INSERT INTO users (id, email, password_hash) VALUES (:id, :email, 'x')"),
                {"id": user, "email": f"{user}@example.com"},
            )

            for document, platform, metadata in (
                (web, "web", "{}"),
                (video, "youtube", '{"transcript_language": "en", "transcript_is_generated": true}'),
            ):
                db.execute(
                    text(
                        "INSERT INTO documents (id, user_id, original_url, canonical_url, "
                        "source_platform, source_metadata) VALUES "
                        "(:id, :user, :url, :url, :platform, CAST(:metadata AS jsonb))"
                    ),
                    {"id": document, "user": user, "url": str(document),
                     "platform": platform, "metadata": metadata},
                )

            db.execute(
                text(
                    "INSERT INTO chunks (id, document_id, user_id, chunk_index, content, "
                    "start_char, end_char, start_seconds, end_seconds) VALUES "
                    "(:a, :web, :user, 0, 'paging', 0, 6, NULL, NULL), "
                    "(:b, :video, :user, 0, 'forking', 0, 7, 1.5, 3.5)"
                ),
                {"a": uuid4(), "b": uuid4(), "web": web, "video": video, "user": user},
            )

            migration.upgrade()

        rows = {
            row.content: row
            for row in db.execute(
                text("SELECT * FROM chunks WHERE user_id = :user"), {"user": user}
            )
        }
        article, transcript = rows["paging"], rows["forking"]

        assert (article.modality, article.extraction_method) == ("article_text", "trafilatura")
        assert article.source_metadata == {}
        assert (transcript.modality, transcript.extraction_method) == ("transcript", "youtube_transcript_api")
        assert transcript.source_metadata == {"language": "en", "is_generated": True}
        assert (transcript.start_char, transcript.end_char) == (0, 7)
        assert (transcript.start_seconds, transcript.end_seconds) == (1.5, 3.5)
        assert "forking" in str(transcript.tsv) or "fork" in str(transcript.tsv)

        # Downgrade keeps offset chunks and drops only those the old schema cannot hold.
        db.execute(
            text(
                "INSERT INTO chunks (id, document_id, user_id, chunk_index, content, modality) "
                "VALUES (:id, :video, :user, 1, 'slide', 'ocr')"
            ),
            {"id": uuid4(), "video": video, "user": user},
        )

        with Operations.context(MigrationContext.configure(db)):
            migration.downgrade()

        remaining = db.scalars(
            text("SELECT content FROM chunks WHERE user_id = :user ORDER BY content"), {"user": user}
        ).all()
        assert remaining == ["forking", "paging"]

        transaction.rollback()
