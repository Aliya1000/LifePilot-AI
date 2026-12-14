"""Pydantic v2 schemas for read-only in-memory What-If Schedule Simulation."""

from datetime import datetime, timezone
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models.enums import BlockType, TaskPriority
from app.scheduling.simulator import SimulationDiffStatus
from app.schemas.schedule import (
    DeadlineRiskWarningResponse,
    ScheduleConflictResponse,
    UnscheduledTaskResponse,
)


def _require_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Datetime must be timezone-aware (include offset or 'Z').")
    return value.astimezone(timezone.utc)


class WhatIfTaskOverrideSchema(BaseModel):
    """Temporary in-memory override applied to an existing task during simulation."""

    task_id: UUID
    remaining_duration_minutes: int | None = Field(default=None, gt=0, le=10080)
    deadline: datetime | None = None
    clear_deadline: bool = False
    priority: TaskPriority | None = None
    splittable: bool | None = None
    exclude_from_schedule: bool = False

    @field_validator("deadline")
    @classmethod
    def validate_deadline_utc(cls, value: datetime | None) -> datetime | None:
        return _require_utc(value)

    @model_validator(mode="after")
    def validate_deadline_flags(self) -> "WhatIfTaskOverrideSchema":
        if self.clear_deadline and self.deadline is not None:
            raise ValueError("Cannot set both 'deadline' and 'clear_deadline=True'.")
        return self


class WhatIfHypotheticalTaskSchema(BaseModel):
    """Optional hypothetical task added only inside the What-If simulation."""

    title: str = Field(..., min_length=1, max_length=200)
    duration_minutes: int = Field(..., gt=0, le=10080)
    priority: TaskPriority = TaskPriority.MEDIUM
    deadline: datetime | None = None
    splittable: bool = True

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Hypothetical task title cannot be blank.")
        return cleaned

    @field_validator("deadline")
    @classmethod
    def validate_deadline_utc(cls, value: datetime | None) -> datetime | None:
        return _require_utc(value)


class WhatIfInterruptionSchema(BaseModel):
    """Temporary unavailable period tested in the What-If simulation."""

    start_time: datetime
    duration_minutes: int = Field(..., gt=0, le=1440)
    title: str = Field(default="Hypothetical Interruption", min_length=1, max_length=200)

    @field_validator("start_time")
    @classmethod
    def validate_start_utc(cls, value: datetime) -> datetime:
        normalized = _require_utc(value)
        assert normalized is not None
        return normalized

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Interruption title cannot be blank.")
        return cleaned


class WhatIfSimulateRequest(BaseModel):
    """Input scenario for read-only in-memory schedule simulation."""

    horizon_days: int = Field(default=3, ge=1, le=14)
    replan_movable_blocks: bool = True
    task_overrides: list[WhatIfTaskOverrideSchema] = Field(
        default_factory=list, max_length=50
    )
    hypothetical_tasks: list[WhatIfHypotheticalTaskSchema] = Field(
        default_factory=list, max_length=20
    )
    interruptions: list[WhatIfInterruptionSchema] = Field(
        default_factory=list, max_length=20
    )


class SimulatedBlockViewResponse(BaseModel):
    """Block snapshot inside original or simulated schedule timelines."""

    block_id: UUID | None
    task_id: UUID | None
    title: str
    start_time: datetime
    end_time: datetime
    block_type: BlockType
    is_locked: bool
    is_immovable: bool


class SimulationBlockDiffResponse(BaseModel):
    """Before/after diff for each block in the simulated comparison."""

    status: SimulationDiffStatus
    title: str
    task_id: UUID | None
    block_id: UUID | None = None
    previous_start_time: datetime | None = None
    previous_end_time: datetime | None = None
    simulated_start_time: datetime | None = None
    simulated_end_time: datetime | None = None


class SimulationMetricsResponse(BaseModel):
    """Quantitative comparison between original and simulated schedules."""

    original_scheduled_minutes: int
    simulated_scheduled_minutes: int
    scheduled_minutes_delta: int
    original_block_count: int
    simulated_block_count: int
    moved_blocks_count: int
    added_blocks_count: int
    removed_blocks_count: int
    original_conflicts_count: int
    simulated_conflicts_count: int
    deadline_warnings_count: int
    unscheduled_tasks_count: int


class WhatIfSimulateResponse(BaseModel):
    """Complete read-only What-If comparison returned without any DB writes."""

    original_blocks: list[SimulatedBlockViewResponse] = Field(default_factory=list)
    simulated_blocks: list[SimulatedBlockViewResponse] = Field(default_factory=list)
    block_diffs: list[SimulationBlockDiffResponse] = Field(default_factory=list)
    metrics: SimulationMetricsResponse
    conflicts: list[ScheduleConflictResponse] = Field(default_factory=list)
    unscheduled_tasks: list[UnscheduledTaskResponse] = Field(default_factory=list)
    deadline_warnings: list[DeadlineRiskWarningResponse] = Field(default_factory=list)
    planning_start_utc: datetime
    planning_end_utc: datetime
