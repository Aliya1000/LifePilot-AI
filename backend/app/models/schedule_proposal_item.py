"""ScheduleProposalItem SQLAlchemy model."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Enum as SAEnum, ForeignKey, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.enums import ProposalActionType

if TYPE_CHECKING:
    from app.models.schedule_block import ScheduleBlock
    from app.models.schedule_proposal import ScheduleProposal
    from app.models.task import Task


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class ScheduleProposalItem(Base):
    """Single CREATE, MOVE, or CANCEL schedule change inside a proposal."""

    __tablename__ = "schedule_proposal_items"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    proposal_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("schedule_proposals.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    schedule_block_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("schedule_blocks.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    task_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tasks.id", ondelete="SET NULL"),
        nullable=True,
    )
    action_type: Mapped[ProposalActionType] = mapped_column(
        SAEnum(ProposalActionType, native_enum=False, length=20),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    previous_start_time: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    previous_end_time: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    proposed_start_time: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    proposed_end_time: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        server_default=func.now(),
        nullable=False,
    )

    proposal: Mapped[ScheduleProposal] = relationship(back_populates="items")
    schedule_block: Mapped[ScheduleBlock | None] = relationship(
        back_populates="proposal_items"
    )
    task: Mapped[Task | None] = relationship()
