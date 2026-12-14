"""Pydantic schemas for Task creation, partial updates, and responses."""

from datetime import datetime, timezone
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import TaskPriority, TaskStatus


def _normalize_utc_datetime(value: datetime | None) -> datetime | None:
    """Ensure datetime values include timezone info and normalize them to UTC."""
    if value is None:
        return None
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Datetime must be timezone-aware (include offset or 'Z').")
    return value.astimezone(timezone.utc)


class TaskCreate(BaseModel):
    """Input payload for creating a new task."""

    title: str = Field(..., min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    deadline: datetime | None = None
    estimated_duration_minutes: int = Field(..., gt=0, le=10080)
    remaining_duration_minutes: int | None = Field(default=None, ge=0, le=10080)
    priority: TaskPriority = TaskPriority.MEDIUM
    status: TaskStatus = TaskStatus.TODO
    splittable: bool = True
    raw_input: str | None = Field(default=None, max_length=2000)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Task title cannot be blank.")
        return cleaned

    @field_validator("deadline")
    @classmethod
    def validate_deadline(cls, value: datetime | None) -> datetime | None:
        return _normalize_utc_datetime(value)


class TaskUpdate(BaseModel):
    """Input payload for partial (PATCH) task updates."""

    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    deadline: datetime | None = None
    estimated_duration_minutes: int | None = Field(default=None, gt=0, le=10080)
    remaining_duration_minutes: int | None = Field(default=None, ge=0, le=10080)
    priority: TaskPriority | None = None
    status: TaskStatus | None = None
    splittable: bool | None = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Task title cannot be blank.")
        return cleaned

    @field_validator("deadline")
    @classmethod
    def validate_deadline(cls, value: datetime | None) -> datetime | None:
        return _normalize_utc_datetime(value)


class TaskResponse(BaseModel):
    """Public task representation returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    title: str
    description: str | None
    deadline: datetime | None
    estimated_duration_minutes: int
    remaining_duration_minutes: int
    priority: TaskPriority
    status: TaskStatus
    splittable: bool
    raw_input: str | None
    created_at: datetime
    updated_at: datetime


class TaskListResponse(BaseModel):
    """Paginated list of tasks belonging to the authenticated user."""

    items: list[TaskResponse]
    total: int
    limit: int
    offset: int
