"""add universal content metadata

Revision ID: c6a14f9302bd
Revises: 98c0cf11d010
Create Date: 2026-12-29 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "c6a14f9302bd"
down_revision: Union[str, Sequence[str], None] = "98c0cf11d010"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "documents",
        sa.Column(
            "source_platform",
            sa.String(length=40),
            server_default="web",
            nullable=False,
        ),
    )
    op.add_column(
        "documents",
        sa.Column(
            "content_type",
            sa.String(length=40),
            server_default="article",
            nullable=False,
        ),
    )
    op.add_column(
        "documents",
        sa.Column(
            "source_metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("documents", "source_metadata")
    op.drop_column("documents", "content_type")
    op.drop_column("documents", "source_platform")
