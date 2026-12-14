"""Pydantic v2 schemas for Dynamic Schedule Recovery requests and responses."""

from datetime import datetime, timezone
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.schedule import (
    DeadlineRiskWarningResponse,
    ScheduleBlockResponse,
    ScheduleProposalResponse,
    UnscheduledTaskResponse,
)
from app.schemas.task import TaskResponse


def _require_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Datetime must be timezone-aware (include offset or 'Z').")
    return value.astimezone(timezone.utc)


class TaskDelayRequest(BaseModel):
    """Input for reporting that a task requires additional or updated remaining time."""

    task_id: UUID
    extra_minutes: int | None = Field(default=None, gt=0, le=10080)
    new_remaining_minutes: int | None = Field(default=None, gt=0, le=10080)
    reason: str | None = Field(default=None, max_length=500)
    horizon_days: int = Field(default=3, ge=1, le=14)

    @model_validator(mode="after")
    def validate_duration_input(self) -> "TaskDelayRequest":
        if (self.extra_minutes is None) == (self.new_remaining_minutes is None):
            raise ValueError(
                "Provide exactly one of 'extra_minutes' or 'new_remaining_minutes'."
            )
        return self


class InterruptionRequest(BaseModel):
    """Input for reporting an unexpected interruption window."""

    start_time: datetime
    duration_minutes: int = Field(..., gt=0, le=1440)
    title: str = Field(default="Unexpected Interruption", min_length=1, max_length=200)
    affected_task_id: UUID | None = None
    notes: str | None = Field(default=None, max_length=500)
    horizon_days: int = Field(default=3, ge=1, le=14)

    @field_validator("start_time")
    @classmethod
    def validate_start_utc(cls, value: datetime) -> datetime:
        return _require_utc(value)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Interruption title cannot be blank.")
        return cleaned


class RecoveryAnalyzeRequest(BaseModel):
    """Parameters for general recovery analysis (missed blocks + delayed tasks)."""

    horizon_days: int = Field(default=3, ge=1, le=14)
    include_missed_blocks: bool = True
    delayed_task_ids: list[UUID] | None = None


class RecoveryProposalResponse(BaseModel):
    """Recovery proposal result plus explicit missed blocks and warnings."""

    proposal: ScheduleProposalResponse | None
    missed_block_ids: list[UUID] = Field(default_factory=list)
    affected_task_ids: list[UUID] = Field(default_factory=list)
    unscheduled_tasks: list[UnscheduledTaskResponse] = Field(default_factory=list)
    deadline_warnings: list[DeadlineRiskWarningResponse] = Field(default_factory=list)
    planning_start_utc: datetime
    planning_end_utc: datetime


class RecoveryStatusResponse(BaseModel):
    """Current recovery diagnostic view (missed blocks, delayed tasks, pending proposals)."""

    missed_blocks: list[ScheduleBlockResponse] = Field(default_factory=list)
    delayed_tasks: list[TaskResponse] = Field(default_factory=list)
    pending_recovery_proposals: list[ScheduleProposalResponse] = Field(
        default_factory=list
    )
