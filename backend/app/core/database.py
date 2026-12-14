"""SQLAlchemy 2.0 database engine, session management, and declarative base."""

from collections.abc import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


def create_db_engine(database_url: str | None = None) -> Engine:
    """Create a SQLAlchemy 2.0 engine configured for PostgreSQL."""
    url = database_url or get_settings().database_url
    return create_engine(
        url,
        pool_pre_ping=True,
        future=True,
    )


engine = create_db_engine()

SessionLocal = sessionmaker(
    bind=engine,
    class_=Session,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
)


def get_db() -> Generator[Session, None, None]:
    """Provide a transactional database session per FastAPI request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_database_connection(target_engine: Engine | None = None) -> bool:
    """Verify live PostgreSQL connectivity by executing SELECT 1."""
    db_engine = target_engine or engine
    with db_engine.connect() as connection:
        result = connection.execute(text("SELECT 1")).scalar_one()
        return result == 1
