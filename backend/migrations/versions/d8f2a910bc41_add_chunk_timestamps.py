"""add timestamps to content chunks

Revision ID: d8f2a910bc41
Revises: c6a14f9302bd
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "d8f2a910bc41"
down_revision: Union[str, Sequence[str], None] = "c6a14f9302bd"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("chunks", sa.Column("start_seconds", sa.Float(), nullable=True))
    op.add_column("chunks", sa.Column("end_seconds", sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column("chunks", "end_seconds")
    op.drop_column("chunks", "start_seconds")
