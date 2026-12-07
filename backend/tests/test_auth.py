from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.database import SessionLocal
from app.main import app
from app.models import User


client = TestClient(app)


@pytest.fixture
def test_user():
    email = f"test-{uuid4().hex}@example.com"
    password = "StrongTestPassword123!"

    yield email, password

    # Clean up the test user after each test.
    db = SessionLocal()
    try:
        db.execute(
            delete(User).where(User.email == email)
        )
        db.commit()
    finally:
        db.close()


def test_register_user(test_user):
    email, password = test_user

    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": password},
    )

    assert response.status_code == 201
    assert response.json()["email"] == email
    assert "id" in response.json()
    assert "created_at" in response.json()

    # Confirm that the database stores a hash, not plaintext.
    db = SessionLocal()
    try:
        user = db.scalar(
            select(User).where(User.email == email)
        )

        assert user is not None
        assert user.password_hash != password
        assert user.password_hash.startswith("$argon2id$")
    finally:
        db.close()


def test_duplicate_registration(test_user):
    email, password = test_user

    payload = {"email": email, "password": password}

    first_response = client.post(
        "/api/auth/register",
        json=payload,
    )

    second_response = client.post(
        "/api/auth/register",
        json=payload,
    )

    assert first_response.status_code == 201
    assert second_response.status_code == 409


def test_login_success(test_user):
    email, password = test_user

    client.post(
        "/api/auth/register",
        json={"email": email, "password": password},
    )

    response = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    )

    assert response.status_code == 200
    assert "access_token" in response.json()
    assert response.json()["token_type"] == "bearer"


def test_login_wrong_password(test_user):
    email, password = test_user

    client.post(
        "/api/auth/register",
        json={"email": email, "password": password},
    )

    response = client.post(
        "/api/auth/login",
        json={
            "email": email,
            "password": "WrongPassword123!",
        },
    )

    assert response.status_code == 401


def test_me_requires_authentication():
    response = client.get("/api/auth/me")

    assert response.status_code == 401


def test_me_with_valid_token(test_user):
    email, password = test_user

    client.post(
        "/api/auth/register",
        json={"email": email, "password": password},
    )

    login_response = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    )

    token = login_response.json()["access_token"]

    response = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json()["email"] == email


def test_me_with_invalid_token():
    response = client.get(
        "/api/auth/me",
        headers={"Authorization": "Bearer invalid-token"},
    )

    assert response.status_code == 401
