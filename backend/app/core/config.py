"""Application settings loaded from environment variables."""

from functools import lru_cache
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized configuration for the LifePilot AI backend."""

    app_name: str = "LifePilot AI API"
    app_version: str = "0.1.0"
    environment: str = "development"
    debug: bool = True

    # CORS origins allowed to call the backend during local development & preview
    allowed_origins: List[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
    ]

    # PostgreSQL connection URL loaded from backend/.env (never use SQLite)
    database_url: str = "postgresql+psycopg://postgres:YOUR_POSTGRES_PASSWORD@localhost:5432/lifepilot_db"

    # Placeholder / Auth & AI settings
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_timeout_seconds: float = 15.0
    schedule_lead_time_minutes: int = 5
    jwt_secret_key: str = "change_me_in_local_env"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("schedule_lead_time_minutes")
    @classmethod
    def validate_schedule_lead_time(cls, value: int) -> int:
        """Ensure minimum scheduling lead time is non-negative."""
        if value < 0:
            raise ValueError("SCHEDULE_LEAD_TIME_MINUTES must be >= 0.")
        return value

    @field_validator("jwt_secret_key")
    @classmethod
    def validate_jwt_secret_key(cls, value: str) -> str:
        """Ensure JWT secret key is never empty."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("JWT_SECRET_KEY must not be empty.")
        return cleaned

    @field_validator("database_url")
    @classmethod
    def validate_postgresql_url(cls, value: str) -> str:
        """Ensure DATABASE_URL uses PostgreSQL with psycopg 3 and never SQLite."""
        cleaned = value.strip()
        if cleaned.lower().startswith("sqlite"):
            raise ValueError("SQLite is not permitted; use PostgreSQL with psycopg 3.")
        if not cleaned.startswith("postgresql+psycopg://"):
            raise ValueError(
                "DATABASE_URL must start with 'postgresql+psycopg://' for PostgreSQL + psycopg 3."
            )
        return cleaned

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def parse_allowed_origins(cls, value: object) -> List[str]:
        """Support comma-separated origins in .env as well as JSON lists."""
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        if isinstance(value, list):
            return [str(origin).strip() for origin in value if str(origin).strip()]
        return ["http://localhost:5173", "http://127.0.0.1:5173"]


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance so .env is parsed once."""
    return Settings()
