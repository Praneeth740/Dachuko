"""add GIN index to chunk tsv

Revision ID: 98c0cf11d010
Revises: b4f3ea91c7dd
Create Date: 2026-12-27 21:59:11.606922

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '98c0cf11d010'
down_revision: Union[str, Sequence[str], None] = 'b4f3ea91c7dd'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_index(
        "ix_chunks_tsv",
        "chunks",
        ["tsv"],
        unique=False,
        postgresql_using="gin",
    )
    pass


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        "ix_chunks_tsv",
        table_name="chunks",
    )
    pass
