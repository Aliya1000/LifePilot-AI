"""Task SQLAlchemy model."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.enums import TaskPriority, TaskStatus

if TYPE_CHECKING:
    from app.models.schedule_block import ScheduleBlock
    from app.models.task_log import TaskLog
    from app.models.user import User


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Task(Base):
    """User responsibility or goal that can be scheduled by LifePilot AI."""

    __tablename__ = "tasks"
    __table_args__ = (
        CheckConstraint(
            "estimated_duration_minutes > 0",
            name="ck_tasks_estimated_duration_pos",
        ),
        CheckConstraint(
            "remaining_duration_minutes >= 0",
            name="ck_tasks_remaining_duration_nonneg",
        ),
        Index("ix_tasks_user_deadline", "user_id", "deadline"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    deadline: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=True,
    )
    estimated_duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    remaining_duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    priority: Mapped[TaskPriority] = mapped_column(
        SAEnum(TaskPriority, native_enum=False, length=20),
        default=TaskPriority.MEDIUM,
        nullable=False,
    )
    status: Mapped[TaskStatus] = mapped_column(
        SAEnum(TaskStatus, native_enum=False, length=20),
        default=TaskStatus.TODO,
        index=True,
        nullable=False,
    )
    splittable: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    raw_input: Mapped[str | None] = mapped_column(Text, nullable=True)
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

    user: Mapped[User] = relationship(back_populates="tasks")
    schedule_blocks: Mapped[list[ScheduleBlock]] = relationship(back_populates="task")
    task_logs: Mapped[list[TaskLog]] = relationship(
        back_populates="task",
        cascade="all, delete-orphan",
    )
