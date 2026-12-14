"""User SQLAlchemy model."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.schedule_block import ScheduleBlock
    from app.models.schedule_proposal import ScheduleProposal
    from app.models.task import Task
    from app.models.task_log import TaskLog
    from app.models.user_preference import UserPreference


def utc_now() -> datetime:
    """Return current timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class User(Base):
    """Registered LifePilot AI user account."""

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        index=True,
        nullable=False,
    )
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
        nullable=False,
    )

    preference: Mapped[UserPreference | None] = relationship(
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )
    tasks: Mapped[list[Task]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    schedule_blocks: Mapped[list[ScheduleBlock]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    schedule_proposals: Mapped[list[ScheduleProposal]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    task_logs: Mapped[list[TaskLog]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
