"""Pydantic v2 schemas for natural-language task extraction and draft review."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import TaskPriority


class NaturalLanguageTaskRequest(BaseModel):
    """Authenticated user input for natural-language task extraction."""

    # Reject extra fields (e.g., client_now) so only server-trusted UTC time is used
    model_config = ConfigDict(extra="forbid")

    raw_input: str = Field(..., min_length=3, max_length=1000)

    @field_validator("raw_input")
    @classmethod
    def validate_raw_input(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 3:
            raise ValueError("Task description must contain at least 3 non-space characters.")
        return cleaned


class GeminiRawTaskPayload(BaseModel):
    """Untrusted structured JSON schema parsed directly from Gemini output."""

    model_config = ConfigDict(extra="ignore")

    title: str | None = None
    description: str | None = None
    deadline: str | None = None
    estimated_duration_minutes: Any = None
    priority: str | None = None
    splittable: Any = None
    confidence: float | None = None
    extraction_notes: list[str] = Field(default_factory=list)


class TaskDraft(BaseModel):
    """Validated task draft returned to the user for review before saving."""

    title: str
    description: str | None = None
    deadline: datetime | None = None
    estimated_duration_minutes: int | None = None
    priority: TaskPriority = TaskPriority.MEDIUM
    splittable: bool = True
    raw_input: str


class TaskExtractionResponse(BaseModel):
    """Draft extraction payload with assumptions, invalid fields, and warnings."""

    draft: TaskDraft
    missing_fields: list[str] = Field(default_factory=list)
    assumed_fields: list[str] = Field(default_factory=list)
    invalid_fields: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    requires_user_correction: bool = False
    confidence: float | None = None
