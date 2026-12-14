"""ScheduleProposal SQLAlchemy model."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Enum as SAEnum, ForeignKey, String, Text, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.enums import ProposalStatus, ProposalType

if TYPE_CHECKING:
    from app.models.schedule_proposal_item import ScheduleProposalItem
    from app.models.user import User


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class ScheduleProposal(Base):
    """Pending or resolved schedule change proposal awaiting user decision."""

    __tablename__ = "schedule_proposals"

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
    proposal_type: Mapped[ProposalType] = mapped_column(
        SAEnum(ProposalType, native_enum=False, length=30),
        default=ProposalType.ADAPTIVE_RESCHEDULE,
        nullable=False,
    )
    status: Mapped[ProposalStatus] = mapped_column(
        SAEnum(ProposalStatus, native_enum=False, length=20),
        default=ProposalStatus.PENDING,
        index=True,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        server_default=func.now(),
        nullable=False,
    )
    decision_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    user: Mapped[User] = relationship(back_populates="schedule_proposals")
    items: Mapped[list[ScheduleProposalItem]] = relationship(
        back_populates="proposal",
        cascade="all, delete-orphan",
    )
