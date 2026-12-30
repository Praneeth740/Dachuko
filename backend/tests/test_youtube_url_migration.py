"""Runs the real migration against rows as the previous code stored them."""

import importlib.util
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import select
from sqlalchemy.orm import Session

import app.ingestion.url_utils as url_utils
from app.database import engine
from app.models import Chunk, Document, User


MIGRATION = (
    Path(__file__).parents[1]
    / "migrations/versions/e1a7c3b9d204_canonicalize_youtube_urls.py"
)
ID = "dQw4w9WgXcQ"
OTHER = "AAAAAAAAAAA"

URLS = [
    f"https://youtu.be/{ID}",
    f"http://youtu.be/{ID}/?si=abc",
    f"https://youtu.be:443/{ID}",
    f"https://youtube.com/watch?v={ID}",
    f"https://www.youtube.com/watch?v={ID}&t=30s&list=x",
    f"https://m.youtube.com/watch?feature=share&v={ID}",
    f"https://music.youtube.com/watch?v={ID}",
    f"HTTPS://WWW.YouTube.com./watch?v={ID}#c",
    f"http://youtube.com:443/watch?v={ID}",
    f"https://www.youtube.com/watch?v={ID}&v={OTHER}",
    f"https://www.youtube.com/watch?v=&v={ID}",
    f"https://www.youtube.com/watch?v=bad&v={ID}",
    f"https://youtube.com/shorts/{ID}?feature=share",
    f"https://www.youtube.com/embed/{ID}/",
    f"https://www.youtube.com/live/{ID}",
    f"https://www.youtube.com/watch?v={ID}extra",
    f"https://notyoutube.com/watch?v={ID}",
    f"https://youtube.com.evil.com/watch?v={ID}",
    f"https://example.com/?u=https://youtu.be/{ID}",
    "https://www.youtube.com/@channel",
    "https://www.youtube.com/playlist?list=x",
]


# The old code never stored these (it stripped the dot, and the API rejects
# other ports), but the SQL should still agree with Python about them.
RAW_URLS = [
    f"https://youtu.be./{ID}",
    f"https://youtu.be:8080/{ID}",
    f"https://youtube.com./watch?v={ID}",
    f"https://www.youtube.com../shorts/{ID}",
    f"https://youtube.com:8443/embed/{ID}",
    f"https://www.youtube.com.:9000/live/{ID}",
    f"https://youtube.com:/watch?v={ID}",
]


@pytest.mark.parametrize("url", RAW_URLS)
def test_migration_handles_trailing_dots_and_any_port(db, url):
    document = add(db, new_user(db), url)

    run_migration(db)
    db.refresh(document)

    assert document.canonical_url == f"https://www.youtube.com/watch?v={ID}"
    assert url_utils.canonicalize_url(url) == document.canonical_url


@pytest.mark.parametrize(
    "query, expected",
    [(f"v=&v={ID}", ID), (f"v=bad&v={ID}", None)],
)
def test_blank_and_invalid_first_v(db, query, expected):
    url = f"https://www.youtube.com/watch?{query}"
    document = add(db, new_user(db), url)

    run_migration(db)
    db.refresh(document)

    assert url_utils.youtube_video_id(url) == expected
    assert document.canonical_url == (
        f"https://www.youtube.com/watch?v={expected}" if expected else url
    )


def old_canonical_url(url, monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr(url_utils, "youtube_video_id", lambda url: None)
        return url_utils.canonicalize_url(url)


@pytest.fixture
def db():
    """Everything, including the migration's updates, is rolled back."""

    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(connection) as session:
            yield session
        transaction.rollback()


def run_migration(db):
    spec = importlib.util.spec_from_file_location("youtube_migration", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    with Operations.context(MigrationContext.configure(db.connection())):
        module.upgrade()


def add(db, user, canonical_url, age_days=0):
    document = Document(
        user=user,
        original_url=canonical_url,
        canonical_url=canonical_url,
        created_at=datetime.now(timezone.utc) - timedelta(days=age_days),
    )
    db.add(document)
    db.flush()
    return document


def new_user(db):
    user = User(email=f"migration-{uuid4().hex}@example.com", password_hash="x")
    db.add(user)
    db.flush()
    return user


@pytest.mark.parametrize("url", URLS)
def test_migration_agrees_with_application(db, monkeypatch, url):
    document = add(db, new_user(db), old_canonical_url(url, monkeypatch))

    run_migration(db)
    db.refresh(document)

    assert document.canonical_url == url_utils.canonicalize_url(url)


def test_existing_duplicates_are_preserved(db):
    new_form = f"https://www.youtube.com/watch?v={ID}"
    first, second = new_user(db), new_user(db)

    # First user: the newer row already has the new form.
    short = add(db, first, f"https://youtu.be/{ID}", age_days=3)
    shorts = add(db, first, f"https://youtube.com/shorts/{ID}", age_days=2)
    current = add(db, first, new_form, age_days=1)
    # Second user, same video: no row has the new form yet.
    oldest = add(db, second, f"https://youtu.be/{ID}", age_days=2)
    newest = add(db, second, f"https://youtube.com/live/{ID}", age_days=1)
    db.add(
        Chunk(
            document_id=short.id, user_id=first.id, chunk_index=0,
            content="kept", start_char=0, end_char=4,
        )
    )
    db.flush()

    run_migration(db)
    run_migration(db)  # running it again must be harmless
    db.expire_all()

    assert current.canonical_url == new_form
    assert short.canonical_url == f"https://youtu.be/{ID}"
    assert shorts.canonical_url == f"https://youtube.com/shorts/{ID}"
    assert oldest.canonical_url == new_form
    assert newest.canonical_url == f"https://youtube.com/live/{ID}"
    assert db.scalars(select(Chunk.content).where(Chunk.document_id == short.id)).all() == ["kept"]
