"""add modality and provenance to chunks

Revision ID: f4b2d8a61c35
Revises: e1a7c3b9d204
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "f4b2d8a61c35"
down_revision: Union[str, Sequence[str], None] = "e1a7c3b9d204"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "chunks",
        sa.Column("modality", sa.String(32), nullable=False, server_default="article_text"),
    )
    op.add_column("chunks", sa.Column("extraction_method", sa.String(64), nullable=True))
    op.add_column(
        "chunks",
        sa.Column(
            "source_metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )

    # Until now only two extractors existed, chosen by the document's platform.
    op.execute(
        """
        UPDATE chunks SET extraction_method = 'trafilatura'
        FROM documents
        WHERE documents.id = chunks.document_id
          AND documents.source_platform <> 'youtube'
        """
    )
    op.execute(
        """
        UPDATE chunks SET
            modality = 'transcript',
            extraction_method = 'youtube_transcript_api',
            source_metadata = jsonb_strip_nulls(jsonb_build_object(
                'language', documents.source_metadata -> 'transcript_language',
                'is_generated', documents.source_metadata -> 'transcript_is_generated'
            ))
        FROM documents
        WHERE documents.id = chunks.document_id
          AND documents.source_platform = 'youtube'
        """
    )

    op.alter_column("chunks", "start_char", existing_type=sa.Integer(), nullable=True)
    op.alter_column("chunks", "end_char", existing_type=sa.Integer(), nullable=True)
    op.create_check_constraint(
        "ck_chunks_offsets_paired",
        "chunks",
        "(start_char IS NULL) = (end_char IS NULL)",
    )


def downgrade() -> None:
    op.drop_constraint("ck_chunks_offsets_paired", "chunks", type_="check")
    # The old schema cannot hold chunks without offsets (OCR, visual text).
    # They are deleted; reprocessing after upgrading again recreates them.
    op.execute("DELETE FROM chunks WHERE start_char IS NULL")
    op.alter_column("chunks", "start_char", existing_type=sa.Integer(), nullable=False)
    op.alter_column("chunks", "end_char", existing_type=sa.Integer(), nullable=False)
    op.drop_column("chunks", "source_metadata")
    op.drop_column("chunks", "extraction_method")
    op.drop_column("chunks", "modality")
