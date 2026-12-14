"""Authentication endpoints: register, login, and current user profile."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.security import create_access_token
from app.models.user import User
from app.schemas.auth import (
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)
from app.services.auth_service import (
    authenticate_user,
    build_user_response,
    register_user,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    payload: RegisterRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Register a new user account and return an initial JWT access token."""
    user = register_user(db, payload)
    access_token, expires_in = create_access_token(subject=str(user.id))
    return TokenResponse(
        access_token=access_token,
        expires_in=expires_in,
        user=build_user_response(user),
    )


@router.post(
    "/login",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
)
def login(
    payload: LoginRequest,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Authenticate an existing user and return a short-lived JWT access token."""
    user = authenticate_user(db, payload.email, payload.password)
    access_token, expires_in = create_access_token(subject=str(user.id))
    return TokenResponse(
        access_token=access_token,
        expires_in=expires_in,
        user=build_user_response(user),
    )


@router.get(
    "/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
)
def read_current_user(
    current_user: User = Depends(get_current_user),
) -> UserResponse:
    """Return the authenticated user's safe profile (without password_hash)."""
    return build_user_response(current_user)
