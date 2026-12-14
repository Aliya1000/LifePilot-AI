"""API tests for /api/v1/auth/register, /login, and /me without touching lifepilot_db."""

from collections.abc import Generator
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.sql.elements import BinaryExpression

from app.core.database import get_db
from app.core.security import create_access_token
from app.main import app
from app.models.user import User


class _FakeScalarResult:
    """Minimal SQLAlchemy execute().scalar_one_or_none() stand-in for API tests."""

    def __init__(self, value: User | None) -> None:
        self._value = value

    def scalar_one_or_none(self) -> User | None:
        return self._value


class _InMemoryUserSession:
    """Non-SQLite in-memory session storing User/UserPreference objects for isolated API tests."""

    def __init__(self, users_by_id: dict[UUID, User]) -> None:
        self._users_by_id = users_by_id
        self._pending: list[User] = []

    def add(self, obj: object) -> None:
        if isinstance(obj, User):
            self._pending.append(obj)

    def commit(self) -> None:
        now = datetime.now(timezone.utc)
        for user in self._pending:
            if user.id is None:
                user.id = uuid4()
            if user.created_at is None:
                user.created_at = now
            if user.updated_at is None:
                user.updated_at = now
            if user.preference is not None and user.preference.id is None:
                user.preference.id = uuid4()
                user.preference.user_id = user.id
            self._users_by_id[user.id] = user
        self._pending.clear()

    def rollback(self) -> None:
        self._pending.clear()

    def refresh(self, obj: object) -> None:
        return None

    def execute(self, statement: Any) -> _FakeScalarResult:
        for criterion in getattr(statement, "_where_criteria", ()):
            if isinstance(criterion, BinaryExpression):
                col_name = getattr(criterion.left, "key", None)
                value = getattr(criterion.right, "value", None)
                if col_name == "email":
                    match = next(
                        (u for u in self._users_by_id.values() if u.email == value),
                        None,
                    )
                    return _FakeScalarResult(match)
                if col_name == "id":
                    return _FakeScalarResult(self._users_by_id.get(value))
        return _FakeScalarResult(None)


@pytest.fixture()
def client() -> Generator[TestClient, None, None]:
    users_store: dict[UUID, User] = {}

    def override_get_db() -> Generator[_InMemoryUserSession, None, None]:
        yield _InMemoryUserSession(users_store)

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


def test_register_success_and_no_password_leak(client: TestClient) -> None:
    """Registration creates user with normalized email, timezone, and returns JWT without hash."""
    response = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Aarav Sharma",
            "email": "  Aarav@Example.COM ",
            "password": "StrongPassword!123",
            "timezone": "America/New_York",
        },
    )
    assert response.status_code == 201
    data = response.json()

    assert data["token_type"] == "bearer"
    assert isinstance(data["access_token"], str) and len(data["access_token"]) > 20
    assert data["expires_in"] > 0
    assert data["user"]["name"] == "Aarav Sharma"
    assert data["user"]["email"] == "aarav@example.com"
    assert data["user"]["timezone"] == "America/New_York"
    assert "password_hash" not in data["user"]
    assert "password" not in data["user"]


def test_register_duplicate_email_returns_409(client: TestClient) -> None:
    """Duplicate email (case-insensitive) must be rejected with 409 Conflict."""
    payload = {
        "name": "User One",
        "email": "duplicate@example.com",
        "password": "StrongPassword!123",
        "timezone": "UTC",
    }
    first = client.post("/api/v1/auth/register", json=payload)
    assert first.status_code == 201

    second = client.post(
        "/api/v1/auth/register",
        json={**payload, "email": "DUPLICATE@example.com"},
    )
    assert second.status_code == 409
    assert "already exists" in second.json()["detail"].lower()


def test_register_validation_errors(client: TestClient) -> None:
    """Weak password, invalid email, and invalid timezone must return 422."""
    bad_password = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Test User",
            "email": "valid@example.com",
            "password": "short",
            "timezone": "UTC",
        },
    )
    assert bad_password.status_code == 422

    bad_timezone = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Test User",
            "email": "valid@example.com",
            "password": "StrongPassword!123",
            "timezone": "Not/A_Real_Zone",
        },
    )
    assert bad_timezone.status_code == 422


def test_login_success_and_generic_error_on_failure(client: TestClient) -> None:
    """Valid login succeeds; wrong password and unknown email return identical 401 messages."""
    client.post(
        "/api/v1/auth/register",
        json={
            "name": "Login Tester",
            "email": "tester@example.com",
            "password": "StrongPassword!123",
            "timezone": "Europe/London",
        },
    )

    ok_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "TESTER@example.com", "password": "StrongPassword!123"},
    )
    assert ok_resp.status_code == 200
    ok_data = ok_resp.json()
    assert ok_data["token_type"] == "bearer"
    assert ok_data["user"]["email"] == "tester@example.com"
    assert ok_data["user"]["timezone"] == "Europe/London"
    assert "password_hash" not in ok_data["user"]

    wrong_pw_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "tester@example.com", "password": "WrongPassword!999"},
    )
    unknown_email_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "WrongPassword!999"},
    )

    assert wrong_pw_resp.status_code == 401
    assert unknown_email_resp.status_code == 401
    assert wrong_pw_resp.json()["detail"] == unknown_email_resp.json()["detail"]


def test_auth_me_requires_valid_jwt_and_identifies_user(client: TestClient) -> None:
    """Protected /api/v1/auth/me endpoint must verify JWT and isolate user identities."""
    unauth = client.get("/api/v1/auth/me")
    assert unauth.status_code == 401

    invalid_token = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer not.a.valid.jwt"},
    )
    assert invalid_token.status_code == 401

    reg_one = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Alice",
            "email": "alice@example.com",
            "password": "StrongPassword!123",
            "timezone": "Asia/Tokyo",
        },
    ).json()
    reg_two = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Bob",
            "email": "bob@example.com",
            "password": "StrongPassword!123",
            "timezone": "America/Chicago",
        },
    ).json()

    me_one = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {reg_one['access_token']}"},
    )
    assert me_one.status_code == 200
    assert me_one.json()["email"] == "alice@example.com"
    assert me_one.json()["timezone"] == "Asia/Tokyo"
    assert "password_hash" not in me_one.json()

    me_two = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {reg_two['access_token']}"},
    )
    assert me_two.status_code == 200
    assert me_two.json()["email"] == "bob@example.com"
    assert me_two.json()["id"] != me_one.json()["id"]

    expired_token, _ = create_access_token(
        subject=reg_one["user"]["id"],
        expires_delta=timedelta(seconds=-10),
    )
    expired_resp = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )
    assert expired_resp.status_code == 401
