import asyncio
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import delete

import app.ingestion.service as service

from app.database import SessionLocal
from app.ingestion.service import fail_stale_documents
from app.models import Document, User


@pytest.mark.parametrize(
    "status, age_minutes, expected",
    [
        ("processing", 60, "failed"),
        ("pending", 60, "failed"),
        ("processing", 1, "processing"),
        ("pending", 1, "pending"),
        ("ready", 60, "ready"),
        ("saved", 60, "saved"),
    ],
)
def test_only_abandoned_jobs_are_failed(status, age_minutes, expected):
    db = SessionLocal()
    then = datetime.now(timezone.utc) - timedelta(minutes=age_minutes)
    user = User(email=f"stale-{uuid4().hex}@example.com", password_hash="x")
    document = Document(
        user=user,
        original_url="https://example.com/a",
        canonical_url=f"https://example.com/{uuid4().hex}",
        status=status,
        updated_at=then,
        processing_started_at=then if status == "processing" else None,
    )
    db.add(document)
    db.commit()

    try:
        fail_stale_documents(db, user.id)
        db.refresh(document)

        assert document.status == expected
    finally:
        db.execute(delete(User).where(User.id == user.id))
        db.commit()
        db.close()


def test_slow_but_running_job_is_not_failed(monkeypatch):
    """The job outlives the stale window and survives only by heartbeating."""

    monkeypatch.setattr(service, "HEARTBEAT_SECONDS", 0.1)
    monkeypatch.setattr(service, "STALE_JOB_AFTER", timedelta(seconds=0.5))

    db = SessionLocal()
    user = User(email=f"slow-{uuid4().hex}@example.com", password_hash="x")
    document = Document(
        user=user,
        original_url="https://example.com/a",
        canonical_url=f"https://example.com/{uuid4().hex}",
        status="pending",
    )
    db.add(document)
    db.commit()
    seen = []

    async def slow_fetch(url):
        await asyncio.sleep(1.5)

        with SessionLocal() as other:
            fail_stale_documents(other, user.id)
            seen.append(other.get(Document, document.id).status)

        raise service.FetchError("HTTP_ERROR", "done")

    monkeypatch.setattr(service, "fetch_page", slow_fetch)

    try:
        asyncio.run(service.process_document_background(document.id, user.id))

        assert seen == ["processing"]
    finally:
        db.execute(delete(User).where(User.id == user.id))
        db.commit()
        db.close()


def test_heartbeat_task_is_finished_when_job_returns():
    async def run():
        # A missing document takes the early-return path.
        await service.process_document_background(uuid4(), uuid4())
        return asyncio.all_tasks() - {asyncio.current_task()}

    assert asyncio.run(run()) == set()
