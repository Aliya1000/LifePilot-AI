"""Tests for PostgreSQL database configuration and session helpers."""

from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import check_database_connection, create_db_engine, get_db


def test_settings_rejects_sqlite_url() -> None:
    """SQLite must be rejected so the app never silently falls back from PostgreSQL."""
    with pytest.raises(ValidationError, match="SQLite is not permitted"):
        Settings(database_url="sqlite:///./test.db")


def test_settings_requires_psycopg3_driver() -> None:
    """Database URL must use the postgresql+psycopg driver."""
    with pytest.raises(ValidationError, match="postgresql\\+psycopg://"):
        Settings(database_url="postgresql://postgres:secret@localhost:5432/lifepilot_db")


def test_settings_accepts_valid_postgresql_url() -> None:
    """Valid PostgreSQL + psycopg 3 URL should pass validation."""
    settings = Settings(
        database_url="postgresql+psycopg://postgres:secret@localhost:5432/lifepilot_db"
    )
    assert settings.database_url.startswith("postgresql+psycopg://")


def test_create_db_engine_uses_postgresql_psycopg() -> None:
    """SQLAlchemy engine should configure the psycopg (v3) dialect."""
    engine = create_db_engine(
        "postgresql+psycopg://postgres:placeholder@localhost:5432/lifepilot_db"
    )
    try:
        assert engine.dialect.name == "postgresql"
        assert engine.dialect.driver == "psycopg"
    finally:
        engine.dispose()


def test_get_db_yields_and_closes_session() -> None:
    """get_db dependency must yield a Session and close it after use."""
    generator = get_db()
    session = next(generator)
    assert isinstance(session, Session)
    generator.close()


def test_check_database_connection_runs_select_one() -> None:
    """check_database_connection should return True when SELECT 1 returns 1."""
    mock_conn = MagicMock()
    mock_conn.execute.return_value.scalar_one.return_value = 1

    mock_engine = MagicMock()
    mock_engine.connect.return_value.__enter__.return_value = mock_conn

    assert check_database_connection(mock_engine) is True
    mock_conn.execute.assert_called_once()
