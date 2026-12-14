"""Unit tests for the pure Python in-memory What-If Schedule Simulator."""

from datetime import datetime, time, timezone
from uuid import uuid4

from app.models.enums import BlockStatus, BlockType, TaskPriority, TaskStatus
from app.scheduling.recovery_engine import InterruptionWindow
from app.scheduling.simulator import (
    SimulationDiffStatus,
    WhatIfHypotheticalTask,
    WhatIfTaskOverride,
    simulate_what_if_schedule,
)
from app.scheduling.types import (
    ExistingBlock,
    SchedulingPreferences,
    SchedulingTask,
)


def _utc(hour: int, minute: int = 0, day: int = 14) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=timezone.utc)


def _task(
    *,
    title: str,
    remaining: int,
    priority: TaskPriority = TaskPriority.MEDIUM,
    status: TaskStatus = TaskStatus.SCHEDULED,
    deadline: datetime | None = None,
    splittable: bool = True,
) -> SchedulingTask:
    return SchedulingTask(
        id=uuid4(),
        title=title,
        estimated_duration_minutes=remaining,
        remaining_duration_minutes=remaining,
        priority=priority,
        status=status,
        deadline=deadline,
        splittable=splittable,
        created_at=_utc(8, 0),
    )


def _block(
    *,
    title: str,
    start: datetime,
    end: datetime,
    task_id=None,
    block_type: BlockType = BlockType.TASK,
    status: BlockStatus = BlockStatus.PLANNED,
    is_locked: bool = False,
) -> ExistingBlock:
    return ExistingBlock(
        id=uuid4(),
        title=title,
        start_time=start,
        end_time=end,
        block_type=block_type,
        status=status,
        is_locked=is_locked,
        task_id=task_id,
    )


def test_simulate_overrides_duration_priority_and_preserves_immutability() -> None:
    """Overriding task duration & priority updates simulated schedule without mutating inputs."""
    prefs = SchedulingPreferences(
        timezone="UTC",
        work_start_time=time(9, 0),
        work_end_time=time(17, 0),
        default_buffer_minutes=10,
    )
    t1 = _task(title="Task A", remaining=60, priority=TaskPriority.LOW)
    t2 = _task(title="Task B", remaining=60, priority=TaskPriority.MEDIUM)
    b1 = _block(title="Task A", start=_utc(11, 10), end=_utc(12, 10), task_id=t1.id)
    b2 = _block(title="Task B", start=_utc(10, 0), end=_utc(11, 0), task_id=t2.id)

    result = simulate_what_if_schedule(
        tasks=[t1, t2],
        existing_blocks=[b1, b2],
        preferences=prefs,
        task_overrides=[
            WhatIfTaskOverride(
                task_id=t1.id,
                remaining_duration_minutes=90,
                priority=TaskPriority.CRITICAL,
            )
        ],
        horizon_days=1,
        start_from_utc=_utc(9, 55),
        lead_time_minutes=5,
    )

    # Original objects are untouched
    assert t1.remaining_duration_minutes == 60
    assert t1.priority == TaskPriority.LOW

    assert result.metrics is not None
    assert result.metrics.original_scheduled_minutes == 120
    assert result.metrics.simulated_scheduled_minutes == 150
    assert result.metrics.scheduled_minutes_delta == 30
    assert result.metrics.moved_blocks_count == 2
    assert any(d.status == SimulationDiffStatus.MOVED for d in result.block_diffs)


def test_simulate_interruption_overlapping_locked_block_detects_conflict_and_protects_locked() -> None:
    """An interruption overlapping a locked block reports conflict and protects completed/ongoing/locked blocks."""
    prefs = SchedulingPreferences(
        timezone="UTC",
        work_start_time=time(9, 0),
        work_end_time=time(17, 0),
        default_buffer_minutes=10,
    )
    b_done = _block(
        title="Completed Study",
        start=_utc(9, 0),
        end=_utc(9, 45),
        status=BlockStatus.COMPLETED,
    )
    b_ongoing = _block(
        title="Ongoing Work",
        start=_utc(9, 50),
        end=_utc(10, 30),
        status=BlockStatus.IN_PROGRESS,
    )
    b_locked = _block(
        title="Locked Seminar",
        start=_utc(11, 0),
        end=_utc(12, 0),
        block_type=BlockType.FIXED_EVENT,
        is_locked=True,
    )
    t_move = _task(title="Flexible Task", remaining=60, priority=TaskPriority.HIGH)
    b_move = _block(title="Flexible Task", start=_utc(12, 10), end=_utc(13, 10), task_id=t_move.id)

    interruption = InterruptionWindow(
        start_time=_utc(11, 30),
        end_time=_utc(13, 0),
        title="Unexpected Outage",
    )

    result = simulate_what_if_schedule(
        tasks=[t_move],
        existing_blocks=[b_done, b_ongoing, b_locked, b_move],
        preferences=prefs,
        interruptions=[interruption],
        horizon_days=1,
        start_from_utc=_utc(10, 0),
        lead_time_minutes=5,
    )

    # Conflict between Locked Seminar (11:00-12:00) and Unexpected Outage (11:30-13:00) detected!
    assert len(result.conflicts) == 1
    assert result.conflicts[0].overlap_minutes == 30
    assert result.metrics is not None
    assert result.metrics.simulated_conflicts_count == 1

    # Completed, ongoing, and locked blocks remain UNCHANGED
    unchanged_ids = {
        d.block_id for d in result.block_diffs if d.status == SimulationDiffStatus.UNCHANGED
    }
    assert b_ongoing.id in unchanged_ids
    assert b_locked.id in unchanged_ids

    # Flexible task moves safely past 13:00 outage + 10m buffer (>= 13:10)
    moved = [d for d in result.block_diffs if d.status == SimulationDiffStatus.MOVED]
    assert len(moved) == 1
    assert moved[0].simulated_start_time >= _utc(13, 10)


def test_simulate_hypothetical_task_without_moving_existing_blocks_reports_unscheduled() -> None:
    """With replan_movable_blocks=False, hypothetical task fits only in free gaps or reports unscheduled."""
    prefs = SchedulingPreferences(
        timezone="UTC",
        work_start_time=time(9, 0),
        work_end_time=time(12, 0),
        default_buffer_minutes=10,
    )
    t_existing = _task(title="Existing Task", remaining=120)
    b_existing = _block(title="Existing Task", start=_utc(9, 30), end=_utc(11, 30), task_id=t_existing.id)
    hyp = WhatIfHypotheticalTask(
        id=uuid4(),
        title="Big Freelance Pitch",
        duration_minutes=90,
        deadline=_utc(12, 0),
        splittable=False,
    )

    result = simulate_what_if_schedule(
        tasks=[t_existing],
        existing_blocks=[b_existing],
        preferences=prefs,
        hypothetical_tasks=[hyp],
        replan_movable_blocks=False,
        horizon_days=1,
        start_from_utc=_utc(9, 0),
        lead_time_minutes=5,
    )

    assert len(result.unscheduled_tasks) == 1
    assert result.unscheduled_tasks[0].title == "Big Freelance Pitch"
    assert len(result.deadline_warnings) == 1
    assert result.metrics is not None
    assert result.metrics.unscheduled_tasks_count == 1
    assert result.metrics.deadline_warnings_count == 1
