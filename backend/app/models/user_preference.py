"""UserPreference SQLAlchemy model."""

from __future__ import annotations

import uuid
from datetime import datetime, time, timezone
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, Time, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.user import User


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class UserPreference(Base):
    """Per-user timezone and daily scheduling constraints."""

    __tablename__ = "user_preferences"
    __table_args__ = (
        CheckConstraint("default_buffer_minutes >= 0", name="ck_pref_buffer_nonneg"),
        CheckConstraint("max_focus_block_minutes > 0", name="ck_pref_max_focus_pos"),
        CheckConstraint("min_split_minutes > 0", name="ck_pref_min_split_pos"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    timezone: Mapped[str] = mapped_column(
        String(64),
        default="UTC",
        nullable=False,
    )
    work_start_time: Mapped[time] = mapped_column(
        Time,
        default=time(9, 0),
        nullable=False,
    )
    work_end_time: Mapped[time] = mapped_column(
        Time,
        default=time(21, 0),
        nullable=False,
    )
    default_buffer_minutes: Mapped[int] = mapped_column(
        Integer,
        default=10,
        nullable=False,
    )
    max_focus_block_minutes: Mapped[int] = mapped_column(
        Integer,
        default=90,
        nullable=False,
    )
    min_split_minutes: Mapped[int] = mapped_column(
        Integer,
        default=30,
        nullable=False,
    )
    daily_task_limit: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )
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

    user: Mapped[User] = relationship(back_populates="preference")
