"""ScheduleBlock SQLAlchemy model."""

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
    String,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.enums import BlockStatus, BlockType

if TYPE_CHECKING:
    from app.models.schedule_proposal_item import ScheduleProposalItem
    from app.models.task import Task
    from app.models.user import User


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class ScheduleBlock(Base):
    """Committed time block on a user's saved schedule."""

    __tablename__ = "schedule_blocks"
    __table_args__ = (
        CheckConstraint("end_time > start_time", name="ck_schedule_blocks_time_order"),
        Index(
            "ix_schedule_blocks_user_time",
            "user_id",
            "start_time",
            "end_time",
        ),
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
    task_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tasks.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    start_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    end_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    block_type: Mapped[BlockType] = mapped_column(
        SAEnum(BlockType, native_enum=False, length=30),
        default=BlockType.TASK,
        nullable=False,
    )
    status: Mapped[BlockStatus] = mapped_column(
        SAEnum(BlockStatus, native_enum=False, length=20),
        default=BlockStatus.PLANNED,
        nullable=False,
    )
    is_locked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    external_source: Mapped[str | None] = mapped_column(String(30), nullable=True)
    external_event_id: Mapped[str | None] = mapped_column(
        String(255),
        index=True,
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

    user: Mapped[User] = relationship(back_populates="schedule_blocks")
    task: Mapped[Task | None] = relationship(back_populates="schedule_blocks")
    proposal_items: Mapped[list[ScheduleProposalItem]] = relationship(
        back_populates="schedule_block"
    )
