"""Unit tests for password hashing, JWT tokens, and timezone validation."""

from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app.core.config import get_settings
from app.core.security import (
    TokenValidationError,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.core.timezone import validate_iana_timezone


def test_hash_and_verify_password_argon2() -> None:
    """Password must be hashed with Argon2 and verify cleanly."""
    raw_password = "StrongStudentPass!2026"
    hashed = hash_password(raw_password)

    assert hashed != raw_password
    assert hashed.startswith("$argon2")
    assert verify_password(raw_password, hashed) is True
    assert verify_password("WrongPassword!2026", hashed) is False


def test_create_and_decode_access_token() -> None:
    """Valid access token must decode back to original subject."""
    user_id = "11111111-1111-1111-1111-111111111111"
    token, expires_in = create_access_token(subject=user_id)

    assert expires_in > 0
    payload = decode_access_token(token)
    assert payload["sub"] == user_id
    assert payload["type"] == "access"


def test_expired_access_token_raises_error() -> None:
    """Expired JWT access tokens must be rejected."""
    token, _ = create_access_token(
        subject="11111111-1111-1111-1111-111111111111",
        expires_delta=timedelta(seconds=-5),
    )
    with pytest.raises(TokenValidationError):
        decode_access_token(token)


def test_tampered_access_token_raises_error() -> None:
    """Tokens signed with a wrong secret or altered payload must be rejected."""
    token, _ = create_access_token(subject="11111111-1111-1111-1111-111111111111")
    tampered = f"{token}tamper"
    with pytest.raises(TokenValidationError):
        decode_access_token(tampered)


def test_wrong_token_type_rejected() -> None:
    """Non-access tokens (e.g., refresh type) must not be accepted as access tokens."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    fake_refresh = jwt.encode(
        {
            "sub": "11111111-1111-1111-1111-111111111111",
            "type": "refresh",
            "iat": now,
            "exp": now + timedelta(minutes=10),
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    with pytest.raises(TokenValidationError):
        decode_access_token(fake_refresh)


def test_validate_iana_timezone() -> None:
    """Worldwide IANA timezones validate cleanly and invalid ones raise ValueError."""
    assert validate_iana_timezone("UTC") == "UTC"
    assert validate_iana_timezone("America/New_York") == "America/New_York"
    assert validate_iana_timezone("Asia/Kolkata") == "Asia/Kolkata"
    assert validate_iana_timezone("  ") == "UTC"

    with pytest.raises(ValueError, match="Unsupported IANA timezone"):
        validate_iana_timezone("Invalid/Zone")
