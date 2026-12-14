"""Pydantic v2 schemas for schedule blocks, conflict reports, and proposals."""

from datetime import datetime, timezone
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.enums import (
    BlockStatus,
    BlockType,
    ProposalActionType,
    ProposalStatus,
    ProposalType,
)


def _require_utc(value: datetime) -> datetime:
    """Validate that a datetime includes a timezone and normalize it to UTC."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Datetime must be timezone-aware (include offset or 'Z').")
    return value.astimezone(timezone.utc)


class ScheduleBlockCreate(BaseModel):
    """Input schema for manually adding a fixed/locked block to the schedule."""

    title: str = Field(..., min_length=1, max_length=200)
    start_time: datetime
    end_time: datetime
    block_type: BlockType = BlockType.FIXED_EVENT
    is_locked: bool = True
    task_id: UUID | None = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Block title cannot be blank.")
        return cleaned

    @field_validator("start_time", "end_time")
    @classmethod
    def validate_times_utc(cls, value: datetime) -> datetime:
        return _require_utc(value)

    @model_validator(mode="after")
    def validate_time_order(self) -> "ScheduleBlockCreate":
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be strictly after start_time.")
        return self


class ScheduleBlockResponse(BaseModel):
    """Committed schedule block returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    task_id: UUID | None
    title: str
    start_time: datetime
    end_time: datetime
    block_type: BlockType
    status: BlockStatus
    is_locked: bool
    external_source: str | None
    external_event_id: str | None
    created_at: datetime
    updated_at: datetime


class ScheduleConflictResponse(BaseModel):
    """Describes an overlap between two committed schedule blocks."""

    block_a_id: UUID | None
    block_a_title: str
    block_a_start: datetime
    block_a_end: datetime
    block_b_id: UUID | None
    block_b_title: str
    block_b_start: datetime
    block_b_end: datetime
    overlap_minutes: int


class ScheduleGenerateRequest(BaseModel):
    """Parameters for deterministic schedule proposal generation."""

    horizon_days: int = Field(default=3, ge=1, le=14)
    task_ids: list[UUID] | None = None
    title: str | None = Field(default=None, max_length=200)


class ScheduleProposalItemResponse(BaseModel):
    """Single proposed CREATE, MOVE, or CANCEL change inside a proposal."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    proposal_id: UUID
    schedule_block_id: UUID | None
    task_id: UUID | None
    action_type: ProposalActionType
    title: str
    previous_start_time: datetime | None
    previous_end_time: datetime | None
    proposed_start_time: datetime | None
    proposed_end_time: datetime | None
    reason: str | None
    created_at: datetime


class ScheduleProposalResponse(BaseModel):
    """Pending or decided schedule proposal."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    title: str
    description: str | None
    proposal_type: ProposalType
    status: ProposalStatus
    created_at: datetime
    decision_at: datetime | None
    items: list[ScheduleProposalItemResponse] = Field(default_factory=list)


class DeadlineRiskWarningResponse(BaseModel):
    """Warning emitted when a task cannot fit completely before its deadline."""

    task_id: UUID
    title: str
    deadline: datetime
    unscheduled_minutes: int
    message: str


class UnscheduledTaskResponse(BaseModel):
    """Explicit details for tasks that could not be fully scheduled."""

    task_id: UUID
    title: str
    requested_minutes: int
    scheduled_minutes: int
    unscheduled_minutes: int
    reason: str


class ScheduleGenerateResponse(BaseModel):
    """Result of deterministic schedule generation (never auto-commits blocks)."""

    proposal: ScheduleProposalResponse | None
    unscheduled_tasks: list[UnscheduledTaskResponse] = Field(default_factory=list)
    deadline_warnings: list[DeadlineRiskWarningResponse] = Field(default_factory=list)
    planning_start_utc: datetime
    planning_end_utc: datetime
