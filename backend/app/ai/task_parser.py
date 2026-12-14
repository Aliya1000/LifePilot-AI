"""Validates untrusted Gemini JSON output into a reviewable TaskExtractionResponse."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Protocol
from zoneinfo import ZoneInfo

from pydantic import ValidationError

from app.ai.prompts import (
    TASK_EXTRACTION_SYSTEM_INSTRUCTION,
    build_task_extraction_prompt,
)
from app.core.timezone import validate_iana_timezone
from app.models.enums import TaskPriority
from app.schemas.ai_task import (
    GeminiRawTaskPayload,
    TaskDraft,
    TaskExtractionResponse,
)

SUGGESTED_DEFAULT_DURATION_MINUTES = 60
MAX_REASONABLE_DURATION_MINUTES = 10080  # 7 days


class AIResponseValidationError(Exception):
    """Raised when Gemini output cannot be parsed into a JSON task structure."""


class TaskExtractionClient(Protocol):
    """Protocol implemented by GeminiTaskClient and test doubles."""

    def generate_task_json(self, system_instruction: str, user_prompt: str) -> str:
        """Return raw JSON text generated from the prompt."""


def _parse_deadline(
    raw_deadline: str | None,
    user_timezone: str,
    missing_fields: list[str],
    invalid_fields: list[str],
    warnings: list[str],
) -> tuple[datetime | None, bool]:
    """Parse Gemini's deadline string safely to UTC without trusting invalid dates."""
    if raw_deadline is None or not str(raw_deadline).strip():
        missing_fields.append("deadline")
        return None, False

    cleaned = str(raw_deadline).strip()
    if cleaned.endswith("Z"):
        cleaned = f"{cleaned[:-1]}+00:00"

    try:
        parsed = datetime.fromisoformat(cleaned)
    except ValueError:
        invalid_fields.append("deadline")
        warnings.append(
            f"AI returned an invalid deadline ('{raw_deadline}'). Please choose a deadline manually."
        )
        return None, True

    if parsed.tzinfo is None or parsed.utcoffset() is None:
        parsed = parsed.replace(tzinfo=ZoneInfo(user_timezone))

    return parsed.astimezone(timezone.utc), False


def _parse_duration(
    raw_duration: object,
    missing_fields: list[str],
    assumed_fields: list[str],
    invalid_fields: list[str],
    warnings: list[str],
) -> tuple[int | None, bool]:
    """Handle missing duration (60m assumption) vs invalid duration (never silently clamp)."""
    if raw_duration is None:
        missing_fields.append("estimated_duration_minutes")
        assumed_fields.append("estimated_duration_minutes")
        warnings.append(
            "No duration was mentioned; suggested 60 minutes as an assumption. "
            "Please review or edit before saving."
        )
        return SUGGESTED_DEFAULT_DURATION_MINUTES, False

    if isinstance(raw_duration, bool) or not isinstance(raw_duration, int):
        invalid_fields.append("estimated_duration_minutes")
        warnings.append(
            f"AI returned an invalid duration ({raw_duration!r}). "
            "Please enter a valid whole-minute duration before saving."
        )
        return None, True

    if raw_duration <= 0 or raw_duration > MAX_REASONABLE_DURATION_MINUTES:
        invalid_fields.append("estimated_duration_minutes")
        warnings.append(
            f"AI returned an unreasonable duration ({raw_duration} minutes). "
            f"Please enter a duration between 1 and {MAX_REASONABLE_DURATION_MINUTES} minutes before saving."
        )
        return None, True

    return raw_duration, False


def _parse_priority(
    raw_priority: str | None,
    assumed_fields: list[str],
    invalid_fields: list[str],
    warnings: list[str],
) -> tuple[TaskPriority, bool]:
    if raw_priority is None or not str(raw_priority).strip():
        assumed_fields.append("priority")
        return TaskPriority.MEDIUM, False

    normalized = str(raw_priority).strip().upper()
    try:
        return TaskPriority(normalized), False
    except ValueError:
        invalid_fields.append("priority")
        warnings.append(
            f"AI returned an unrecognized priority ('{raw_priority}'); defaulted to MEDIUM for review."
        )
        return TaskPriority.MEDIUM, True


def _parse_splittable(
    raw_splittable: object,
    assumed_fields: list[str],
    warnings: list[str],
) -> bool:
    if raw_splittable is None:
        assumed_fields.append("splittable")
        return True
    if isinstance(raw_splittable, bool):
        return raw_splittable
    warnings.append("AI returned an unclear splittable flag; defaulted to true for review.")
    assumed_fields.append("splittable")
    return True


def validate_gemini_task_json(
    raw_json_text: str,
    raw_input: str,
    user_timezone: str,
) -> TaskExtractionResponse:
    """Parse and validate untrusted Gemini JSON output into a reviewable draft."""
    try:
        decoded = json.loads(raw_json_text)
    except json.JSONDecodeError as exc:
        raise AIResponseValidationError(
            "AI response was not valid JSON; please enter task details manually."
        ) from exc

    if not isinstance(decoded, dict):
        raise AIResponseValidationError(
            "AI response must be a JSON object; please enter task details manually."
        )

    try:
        raw_payload = GeminiRawTaskPayload.model_validate(decoded)
    except ValidationError as exc:
        raise AIResponseValidationError(
            "AI response did not match the expected task format."
        ) from exc

    safe_tz = validate_iana_timezone(user_timezone)
    missing_fields: list[str] = []
    assumed_fields: list[str] = []
    invalid_fields: list[str] = []
    warnings: list[str] = []
    requires_correction = False

    cleaned_title = (raw_payload.title or "").strip()
    if not cleaned_title:
        missing_fields.append("title")
        requires_correction = True
        cleaned_title = raw_input.strip()[:200]
        warnings.append("AI did not extract a clear title; used your input text for review.")
    elif len(cleaned_title) > 200:
        cleaned_title = cleaned_title[:200].rstrip()
        warnings.append("Extracted title exceeded 200 characters and was shortened for review.")

    description = (
        raw_payload.description.strip()
        if isinstance(raw_payload.description, str) and raw_payload.description.strip()
        else None
    )

    deadline, bad_deadline = _parse_deadline(
        raw_payload.deadline,
        safe_tz,
        missing_fields,
        invalid_fields,
        warnings,
    )
    duration, bad_duration = _parse_duration(
        raw_payload.estimated_duration_minutes,
        missing_fields,
        assumed_fields,
        invalid_fields,
        warnings,
    )
    priority, bad_priority = _parse_priority(
        raw_payload.priority,
        assumed_fields,
        invalid_fields,
        warnings,
    )
    splittable = _parse_splittable(
        raw_payload.splittable,
        assumed_fields,
        warnings,
    )

    requires_correction = requires_correction or bad_deadline or bad_duration or bad_priority

    confidence = raw_payload.confidence
    if confidence is not None and not (0.0 <= confidence <= 1.0):
        confidence = None

    for note in raw_payload.extraction_notes:
        cleaned_note = note.strip()
        if cleaned_note and cleaned_note not in warnings:
            warnings.append(cleaned_note)

    draft = TaskDraft(
        title=cleaned_title,
        description=description,
        deadline=deadline,
        estimated_duration_minutes=duration,
        priority=priority,
        splittable=splittable,
        raw_input=raw_input,
    )

    return TaskExtractionResponse(
        draft=draft,
        missing_fields=missing_fields,
        assumed_fields=assumed_fields,
        invalid_fields=invalid_fields,
        warnings=warnings,
        requires_user_correction=requires_correction,
        confidence=confidence,
    )


def extract_task_draft(
    raw_input: str,
    user_timezone: str,
    client: TaskExtractionClient,
    now_utc: datetime | None = None,
) -> TaskExtractionResponse:
    """Orchestrate prompt creation, Gemini extraction, and strict Pydantic validation."""
    prompt = build_task_extraction_prompt(
        raw_input=raw_input,
        user_timezone=user_timezone,
        now_utc=now_utc,
    )
    raw_json_text = client.generate_task_json(
        system_instruction=TASK_EXTRACTION_SYSTEM_INSTRUCTION,
        user_prompt=prompt,
    )
    return validate_gemini_task_json(
        raw_json_text=raw_json_text,
        raw_input=raw_input,
        user_timezone=user_timezone,
    )
