"""Authentication service handling registration and credential verification."""

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.security import hash_password, verify_password
from app.models.user import User
from app.models.user_preference import UserPreference
from app.schemas.auth import RegisterRequest, UserResponse

# Used when an email is not found so login timing stays consistent
_DUMMY_PASSWORD_HASH = hash_password("lifepilot-timing-guard-placeholder")


def build_user_response(user: User) -> UserResponse:
    """Convert a User ORM instance (with preference) into a safe public schema."""
    timezone_value = user.preference.timezone if user.preference is not None else "UTC"
    return UserResponse(
        id=user.id,
        name=user.name,
        email=user.email,
        timezone=timezone_value,
        created_at=user.created_at,
    )


def register_user(db: Session, payload: RegisterRequest) -> User:
    """Register a new user and initialize their UserPreference row atomically."""
    normalized_email = payload.email.strip().lower()

    existing_user = db.execute(
        select(User).where(User.email == normalized_email)
    ).scalar_one_or_none()
    if existing_user is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = User(
        name=payload.name,
        email=normalized_email,
        password_hash=hash_password(payload.password),
    )
    user.preference = UserPreference(timezone=payload.timezone)

    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        ) from exc

    db.refresh(user)
    return user


def authenticate_user(db: Session, email: str, password: str) -> User:
    """Verify email and password without leaking whether an email is registered."""
    normalized_email = email.strip().lower()
    user = db.execute(
        select(User)
        .options(joinedload(User.preference))
        .where(User.email == normalized_email)
    ).scalar_one_or_none()

    if user is None:
        verify_password(password, _DUMMY_PASSWORD_HASH)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not verify_password(password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user
