"""canonicalize existing YouTube document URLs

Revision ID: e1a7c3b9d204
Revises: d8f2a910bc41
"""

from typing import Sequence, Union

from alembic import op

revision: str = "e1a7c3b9d204"
down_revision: Union[str, Sequence[str], None] = "d8f2a910bc41"
branch_labels = None
depends_on = None


# Plain PostgreSQL. Matches youtube_video_id(): the first non-empty v= wins.
SQL = r"""
    WITH parsed AS (
        SELECT id, user_id, created_at, canonical_url,
               'https://www.youtube.com/watch?v=' || COALESCE(
                   substring(canonical_url FROM
                       '^https?://youtu\.be\.*(?::[0-9]*)?/([A-Za-z0-9_-]{11})(?:[/?]|$)'),
                   substring(canonical_url FROM
                       '^https?://(?:[a-z0-9-]+\.)*youtube\.com\.*(?::[0-9]*)?/(?:shorts|embed|live)/([A-Za-z0-9_-]{11})(?:[/?]|$)'),
                   substring(canonical_url FROM
                       '^https?://(?:[a-z0-9-]+\.)*youtube\.com\.*(?::[0-9]*)?/watch\?(?:(?!v=[^&])[^&]*&)*v=([A-Za-z0-9_-]{11})(?:&|$)')
               ) AS new_url
        FROM documents
    ),
    ranked AS (
        SELECT id, user_id, new_url,
               row_number() OVER (
                   PARTITION BY user_id, new_url
                   ORDER BY (canonical_url = new_url) DESC, created_at, id
               ) AS position
        FROM parsed
        WHERE new_url IS NOT NULL
    )
    UPDATE documents
    SET canonical_url = ranked.new_url
    FROM ranked
    WHERE documents.id = ranked.id
      AND ranked.position = 1
      AND documents.canonical_url <> ranked.new_url
"""


def upgrade() -> None:
    # If a user already saved the same video twice, only one row is
    # rewritten (one already in the new form, else the oldest).
    # Nothing is deleted.
    # A bare colon means "bind parameter" to SQLAlchemy, so escape them all.
    op.execute(SQL.replace(":", r"\:"))


def downgrade() -> None:
    # The previous URL forms are not worth restoring; original_url is intact.
    pass
