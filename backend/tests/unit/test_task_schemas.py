"""Unit tests for Task Pydantic schemas and timezone-aware deadline validation."""

from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.models.enums import TaskPriority, TaskStatus
from app.schemas.task import TaskCreate, TaskUpdate


def test_task_create_normalizes_timezone_aware_deadline_to_utc() -> None:
    """Deadlines with non-UTC offsets must be normalized to UTC."""
    payload = TaskCreate(
        title="  Finish DBMS Lab  ",
        estimated_duration_minutes=90,
        deadline="2026-12-20T18:30:00+05:30",
        priority=TaskPriority.HIGH,
    )
    assert payload.title == "Finish DBMS Lab"
    assert payload.deadline == datetime(2026, 12, 20, 13, 0, tzinfo=timezone.utc)
    assert payload.remaining_duration_minutes is None
    assert payload.status == TaskStatus.TODO


def test_task_create_rejects_naive_deadline() -> None:
    """Naive datetimes without timezone offsets must fail validation."""
    with pytest.raises(ValidationError, match="timezone-aware"):
        TaskCreate(
            title="Naive Deadline Task",
            estimated_duration_minutes=60,
            deadline="2026-12-20T18:30:00",
        )


def test_task_create_rejects_blank_title_and_invalid_durations() -> None:
    """Blank titles, non-positive estimates, and negative remaining durations must fail."""
    with pytest.raises(ValidationError, match="blank"):
        TaskCreate(title="   ", estimated_duration_minutes=30)

    with pytest.raises(ValidationError):
        TaskCreate(title="Zero estimate", estimated_duration_minutes=0)

    with pytest.raises(ValidationError):
        TaskCreate(
            title="Negative remaining",
            estimated_duration_minutes=60,
            remaining_duration_minutes=-5,
        )


def test_task_update_tracks_only_explicit_fields() -> None:
    """PATCH schema must only include explicitly supplied fields when exclude_unset=True."""
    payload = TaskUpdate(status=TaskStatus.IN_PROGRESS, description=None)
    dumped = payload.model_dump(exclude_unset=True)
    assert dumped == {"status": TaskStatus.IN_PROGRESS, "description": None}


def test_task_update_rejects_naive_deadline() -> None:
    """PATCH deadline must also enforce timezone awareness."""
    with pytest.raises(ValidationError, match="timezone-aware"):
        TaskUpdate(deadline="2026-12-21T10:00:00")
