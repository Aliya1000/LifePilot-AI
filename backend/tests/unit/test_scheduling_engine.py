"""Unit tests for the pure Python deterministic adaptive scheduling engine."""

from datetime import datetime, time, timedelta, timezone
from uuid import uuid4

import pytest

from app.models.enums import BlockStatus, BlockType, TaskPriority, TaskStatus
from app.scheduling.allocator import generate_schedule_plan, rank_tasks_deterministically
from app.scheduling.conflicts import (
    SchedulingConflictError,
    assert_no_overlaps,
    detect_overlaps,
    is_immovable_block,
)
from app.scheduling.types import (
    ExistingBlock,
    PlannedBlock,
    SchedulingPreferences,
    SchedulingTask,
)


def _utc(year: int, month: int, day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=timezone.utc)


def _make_task(
    *,
    title: str = "Task",
    duration: int = 60,
    remaining: int | None = None,
    priority: TaskPriority = TaskPriority.MEDIUM,
    status: TaskStatus = TaskStatus.TODO,
    deadline: datetime | None = None,
    splittable: bool = True,
    created_at: datetime | None = None,
) -> SchedulingTask:
    return SchedulingTask(
        id=uuid4(),
        title=title,
        estimated_duration_minutes=duration,
        remaining_duration_minutes=duration if remaining is None else remaining,
        priority=priority,
        status=status,
        deadline=deadline,
        splittable=splittable,
        created_at=created_at or _utc(2026, 12, 14, 8, 0),
    )


def _make_block(
    *,
    title: str = "Block",
    start: datetime,
    end: datetime,
    block_type: BlockType = BlockType.FIXED_EVENT,
    status: BlockStatus = BlockStatus.PLANNED,
    is_locked: bool = True,
    task_id=None,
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


def test_detect_overlaps_and_touching_boundaries() -> None:
    """Touching blocks do not conflict; overlapping blocks are detected and raise error."""
    b1 = _make_block(title="Morning", start=_utc(2026, 12, 14, 9, 0), end=_utc(2026, 12, 14, 10, 0))
    b2 = _make_block(title="Adjacent", start=_utc(2026, 12, 14, 10, 0), end=_utc(2026, 12, 14, 11, 0))
    assert detect_overlaps([b1, b2]) == []
    assert_no_overlaps([b1, b2])

    b3 = PlannedBlock(
        task_id=uuid4(),
        title="Overlapping",
        start_time=_utc(2026, 12, 14, 10, 30),
        end_time=_utc(2026, 12, 14, 11, 30),
    )
    conflicts = detect_overlaps([b1, b2], [b3])
    assert len(conflicts) == 1
    assert conflicts[0].overlap_minutes == 30
    with pytest.raises(SchedulingConflictError):
        assert_no_overlaps([b1, b2], [b3])


def test_immovable_block_rules() -> None:
    """Completed, ongoing, locked, and fixed-event blocks are immovable."""
    completed = _make_block(
        start=_utc(2026, 12, 14, 9, 0),
        end=_utc(2026, 12, 14, 10, 0),
        block_type=BlockType.TASK,
        status=BlockStatus.COMPLETED,
        is_locked=False,
    )
    ongoing = _make_block(
        start=_utc(2026, 12, 14, 10, 0),
        end=_utc(2026, 12, 14, 11, 0),
        block_type=BlockType.TASK,
        status=BlockStatus.IN_PROGRESS,
        is_locked=False,
    )
    fixed = _make_block(
        start=_utc(2026, 12, 14, 11, 0),
        end=_utc(2026, 12, 14, 12, 0),
        block_type=BlockType.FIXED_EVENT,
        status=BlockStatus.PLANNED,
        is_locked=False,
    )
    movable = _make_block(
        start=_utc(2026, 12, 14, 12, 0),
        end=_utc(2026, 12, 14, 13, 0),
        block_type=BlockType.TASK,
        status=BlockStatus.PLANNED,
        is_locked=False,
    )
    assert is_immovable_block(completed) is True
    assert is_immovable_block(ongoing) is True
    assert is_immovable_block(fixed) is True
    assert is_immovable_block(movable) is False


def test_deterministic_ranking_and_repeatability() -> None:
    """Tasks rank deterministically by urgency, priority, deadline, and stable keys."""
    now = _utc(2026, 12, 14, 9, 0)
    low_later = _make_task(title="Low Later", priority=TaskPriority.LOW, deadline=_utc(2026, 12, 16, 18, 0))
    urgent_med = _make_task(title="Urgent Med", priority=TaskPriority.MEDIUM, deadline=_utc(2026, 12, 14, 13, 0))
    critical_no_dl = _make_task(title="Critical Open", priority=TaskPriority.CRITICAL, deadline=None)

    ranked_a = rank_tasks_deterministically([low_later, urgent_med, critical_no_dl], now)
    ranked_b = rank_tasks_deterministically([low_later, urgent_med, critical_no_dl], now)

    assert [t.title for t in ranked_a] == ["Urgent Med", "Critical Open", "Low Later"]
    assert [t.id for t in ranked_a] == [t.id for t in ranked_b]


def test_buffer_applied_consistently_without_double_counting() -> None:
    """New blocks keep exact default_buffer_minutes gap around existing blocks (no 2x padding)."""
    prefs = SchedulingPreferences(
        timezone="UTC",
        work_start_time=time(9, 0),
        work_end_time=time(12, 0),
        default_buffer_minutes=10,
        max_focus_block_minutes=90,
        min_split_minutes=30,
    )
    fixed = _make_block(
        title="Lecture",
        start=_utc(2026, 12, 14, 10, 0),
        end=_utc(2026, 12, 14, 11, 0),
    )
    # Two 50-minute tasks should fit cleanly into 09:00-09:50 and 11:10-12:00 (exact 10m gaps)
    t1 = _make_task(title="Task 1", duration=50, priority=TaskPriority.HIGH)
    t2 = _make_task(title="Task 2", duration=50, priority=TaskPriority.MEDIUM)

    plan = generate_schedule_plan(
        tasks=[t1, t2],
        existing_blocks=[fixed],
        preferences=prefs,
        horizon_days=1,
        start_from_utc=_utc(2026, 12, 14, 9, 0),
        lead_time_minutes=0,
    )

    assert len(plan.planned_blocks) == 2
    assert plan.unscheduled_tasks == []
    assert plan.planned_blocks[0].start_time == _utc(2026, 12, 14, 9, 0)
    assert plan.planned_blocks[0].end_time == _utc(2026, 12, 14, 9, 50)
    assert plan.planned_blocks[1].start_time == _utc(2026, 12, 14, 11, 10)
    assert plan.planned_blocks[1].end_time == _utc(2026, 12, 14, 12, 0)


def test_splittable_task_respects_max_focus_min_split_and_buffers() -> None:
    """A 100m splittable task (max=90, min=30) splits 70+30 on the same day with 10m buffer."""
    prefs = SchedulingPreferences(
        timezone="UTC",
        work_start_time=time(9, 0),
        work_end_time=time(17, 0),
        default_buffer_minutes=10,
        max_focus_block_minutes=90,
        min_split_minutes=30,
    )
    task = _make_task(title="Deep Study", duration=100, splittable=True)

    plan = generate_schedule_plan(
        tasks=[task],
        existing_blocks=[],
        preferences=prefs,
        horizon_days=1,
        start_from_utc=_utc(2026, 12, 14, 9, 0),
        lead_time_minutes=0,
    )

    assert len(plan.planned_blocks) == 2
    assert plan.unscheduled_tasks == []
    b1, b2 = plan.planned_blocks
    assert b1.duration_minutes == 70
    assert b2.duration_minutes == 30
    assert b1.start_time == _utc(2026, 12, 14, 9, 0)
    assert b1.end_time == _utc(2026, 12, 14, 10, 10)
    assert b2.start_time == _utc(2026, 12, 14, 10, 20)
    assert b2.end_time == _utc(2026, 12, 14, 10, 50)


def test_unsplittable_task_skips_small_gap_and_uses_remaining_duration() -> None:
    """Unsplittable task skips too-small morning slot and uses remaining_duration_minutes."""
    prefs = SchedulingPreferences(
        timezone="UTC",
        work_start_time=time(9, 0),
        work_end_time=time(13, 0),
        default_buffer_minutes=10,
        max_focus_block_minutes=90,
        min_split_minutes=30,
    )
    fixed = _make_block(
        title="Standup",
        start=_utc(2026, 12, 14, 9, 45),
        end=_utc(2026, 12, 14, 10, 0),
    )
    # Morning slot before 09:45 minus 10m buffer = 35m (too small for 60m remaining)
    task = _make_task(
        title="Mock Interview",
        duration=120,
        remaining=60,
        splittable=False,
    )

    plan = generate_schedule_plan(
        tasks=[task],
        existing_blocks=[fixed],
        preferences=prefs,
        horizon_days=1,
        start_from_utc=_utc(2026, 12, 14, 9, 0),
        lead_time_minutes=0,
    )

    assert len(plan.planned_blocks) == 1
    assert plan.planned_blocks[0].start_time == _utc(2026, 12, 14, 10, 10)
    assert plan.planned_blocks[0].end_time == _utc(2026, 12, 14, 11, 10)


def test_never_schedules_in_past_or_beyond_deadline_and_warns() -> None:
    """Blocks never start before start_from_utc or end after deadline; warnings are explicit."""
    prefs = SchedulingPreferences(
        timezone="Asia/Kolkata",  # +05:30; 09:00-21:00 IST == 03:30-15:30 UTC
        work_start_time=time(9, 0),
        work_end_time=time(21, 0),
        default_buffer_minutes=10,
        max_focus_block_minutes=90,
        min_split_minutes=30,
    )
    now_utc = _utc(2026, 12, 14, 14, 0)  # 19:30 IST -> only 90m left today (until 15:30 UTC)
    impossible_task = _make_task(
        title="Urgent Paper",
        duration=120,
        splittable=True,
        deadline=_utc(2026, 12, 14, 15, 0),  # only 60m until deadline!
    )

    plan = generate_schedule_plan(
        tasks=[impossible_task],
        existing_blocks=[],
        preferences=prefs,
        horizon_days=2,
        start_from_utc=now_utc,
        lead_time_minutes=0,
    )

    assert len(plan.planned_blocks) == 1
    assert plan.planned_blocks[0].start_time == _utc(2026, 12, 14, 14, 0)
    assert plan.planned_blocks[0].end_time == _utc(2026, 12, 14, 15, 0)
    assert len(plan.unscheduled_tasks) == 1
    assert plan.unscheduled_tasks[0].scheduled_minutes == 60
    assert plan.unscheduled_tasks[0].unscheduled_minutes == 60
    assert len(plan.deadline_warnings) == 1
    assert plan.deadline_warnings[0].unscheduled_minutes == 60


def test_daily_task_limit_spreads_tasks_across_days() -> None:
    """Enforces UserPreference.daily_task_limit across local days."""
    prefs = SchedulingPreferences(
        timezone="UTC",
        work_start_time=time(9, 0),
        work_end_time=time(17, 0),
        default_buffer_minutes=10,
        max_focus_block_minutes=90,
        min_split_minutes=30,
        daily_task_limit=1,
    )
    t1 = _make_task(title="Day 1 Task", duration=60, priority=TaskPriority.HIGH)
    t2 = _make_task(title="Day 2 Task", duration=60, priority=TaskPriority.MEDIUM)

    plan = generate_schedule_plan(
        tasks=[t1, t2],
        existing_blocks=[],
        preferences=prefs,
        horizon_days=2,
        start_from_utc=_utc(2026, 12, 14, 9, 0),
        lead_time_minutes=0,
    )

    assert len(plan.planned_blocks) == 2
    assert plan.planned_blocks[0].start_time.date().isoformat() == "2026-12-14"
    assert plan.planned_blocks[1].start_time.date().isoformat() == "2026-12-15"


def test_completed_or_scheduled_tasks_ignored_and_past_deadline_warned() -> None:
    """Only TODO/DELAYED tasks are scheduled; past deadlines report warning without blocks."""
    prefs = SchedulingPreferences(timezone="UTC")
    done_task = _make_task(title="Already Done", duration=60, status=TaskStatus.COMPLETED)
    expired_task = _make_task(
        title="Missed Deadline",
        duration=45,
        status=TaskStatus.TODO,
        deadline=_utc(2026, 12, 14, 8, 0),
    )

    plan = generate_schedule_plan(
        tasks=[done_task, expired_task],
        existing_blocks=[],
        preferences=prefs,
        horizon_days=1,
        start_from_utc=_utc(2026, 12, 14, 9, 0),
        lead_time_minutes=0,
    )

    assert plan.planned_blocks == []
    assert len(plan.unscheduled_tasks) == 1
    assert plan.unscheduled_tasks[0].task_id == expired_task.id
    assert len(plan.deadline_warnings) == 1
    assert "passed" in plan.deadline_warnings[0].message.lower()


def test_splittable_task_spans_multiple_days() -> None:
    """Large splittable task spills cleanly across consecutive days."""
    prefs = SchedulingPreferences(
        timezone="UTC",
        work_start_time=time(9, 0),
        work_end_time=time(11, 0),  # 120m per day
        default_buffer_minutes=10,
        max_focus_block_minutes=90,
        min_split_minutes=30,
    )
    # Day 1 fits 90m (09:00-10:30); remaining 10:40-11:00 is 20m (< min_split 30m)
    # So remaining 90m spills cleanly onto Day 2 (09:00-10:30)
    big_task = _make_task(title="Capstone Project", duration=180, splittable=True)

    plan = generate_schedule_plan(
        tasks=[big_task],
        existing_blocks=[],
        preferences=prefs,
        horizon_days=2,
        start_from_utc=_utc(2026, 12, 14, 9, 0),
        lead_time_minutes=0,
    )

    assert len(plan.planned_blocks) == 2
    assert plan.unscheduled_tasks == []
    assert plan.planned_blocks[0].start_time == _utc(2026, 12, 14, 9, 0)
    assert plan.planned_blocks[0].end_time == _utc(2026, 12, 14, 10, 30)
    assert plan.planned_blocks[1].start_time == _utc(2026, 12, 15, 9, 0)
    assert plan.planned_blocks[1].end_time == _utc(2026, 12, 15, 10, 30)


def test_deadline_between_two_slots_never_uses_second_slot() -> None:
    """When a deadline falls between two slots, only the pre-deadline slot may be used."""
    prefs = SchedulingPreferences(
        timezone="UTC",
        work_start_time=time(9, 0),
        work_end_time=time(13, 0),
        default_buffer_minutes=10,
        max_focus_block_minutes=90,
        min_split_minutes=30,
    )
    fixed = _make_block(
        title="Lab",
        start=_utc(2026, 12, 14, 10, 0),
        end=_utc(2026, 12, 14, 11, 0),
    )
    # Slot 1 usable = 09:00-09:50 (50m). Deadline = 10:30 (between Slot 1 and Slot 2 11:10-13:00).
    task = _make_task(
        title="Quiz Prep",
        duration=90,
        splittable=True,
        deadline=_utc(2026, 12, 14, 10, 30),
    )

    plan = generate_schedule_plan(
        tasks=[task],
        existing_blocks=[fixed],
        preferences=prefs,
        horizon_days=1,
        start_from_utc=_utc(2026, 12, 14, 9, 0),
        lead_time_minutes=0,
    )

    assert len(plan.planned_blocks) == 1
    assert plan.planned_blocks[0].start_time == _utc(2026, 12, 14, 9, 0)
    assert plan.planned_blocks[0].end_time == _utc(2026, 12, 14, 9, 50)
    assert len(plan.unscheduled_tasks) == 1
    assert plan.unscheduled_tasks[0].unscheduled_minutes == 40
    assert len(plan.deadline_warnings) == 1


def test_overdue_tasks_and_urgency_ranking() -> None:
    """Overdue tasks report unscheduled/warning while tight-slack tasks rank above loose ones."""
    now = _utc(2026, 12, 14, 9, 0)
    overdue = _make_task(title="Overdue", duration=30, deadline=_utc(2026, 12, 14, 8, 0))
    tight_med = _make_task(
        title="Tight Medium",
        duration=60,
        priority=TaskPriority.MEDIUM,
        deadline=_utc(2026, 12, 14, 12, 0),  # slack = 120m <= 360m (band 0)
    )
    loose_high = _make_task(
        title="Loose High",
        duration=60,
        priority=TaskPriority.HIGH,
        deadline=_utc(2026, 12, 17, 18, 0),  # slack > 24h (band 2)
    )

    ranked = rank_tasks_deterministically([loose_high, overdue, tight_med], now)
    assert [t.title for t in ranked] == ["Overdue", "Tight Medium", "Loose High"]

    prefs = SchedulingPreferences(timezone="UTC", work_start_time=time(9, 0), work_end_time=time(13, 0))
    plan = generate_schedule_plan(
        tasks=[loose_high, overdue, tight_med],
        existing_blocks=[],
        preferences=prefs,
        horizon_days=1,
        start_from_utc=now,
        lead_time_minutes=0,
    )
    assert [b.title for b in plan.planned_blocks] == ["Tight Medium", "Loose High"]
    assert len(plan.unscheduled_tasks) == 1
    assert plan.unscheduled_tasks[0].title == "Overdue"


def test_daily_task_limit_counted_across_multi_day_split_task() -> None:
    """A multi-day task occupies daily_task_limit on every day it has a block."""
    prefs = SchedulingPreferences(
        timezone="UTC",
        work_start_time=time(9, 0),
        work_end_time=time(11, 0),  # 120m per day
        default_buffer_minutes=10,
        max_focus_block_minutes=90,
        min_split_minutes=30,
        daily_task_limit=1,
    )
    # Task A takes 90m on Day 1 and 90m on Day 2 (occupying limit=1 on BOTH Day 1 & Day 2)
    task_a = _make_task(title="Multi-Day A", duration=180, priority=TaskPriority.HIGH, splittable=True)
    task_b = _make_task(title="Task B", duration=30, priority=TaskPriority.LOW, splittable=True)

    plan = generate_schedule_plan(
        tasks=[task_a, task_b],
        existing_blocks=[],
        preferences=prefs,
        horizon_days=3,
        start_from_utc=_utc(2026, 12, 14, 9, 0),
        lead_time_minutes=0,
    )

    # Task B must not be placed on Day 1 or Day 2; it must land on Day 3
    b_blocks = [b for b in plan.planned_blocks if b.task_id == task_b.id]
    assert len(b_blocks) == 1
    assert b_blocks[0].start_time.date().isoformat() == "2026-12-16"


def test_buffers_around_workday_boundaries_and_fixed_events() -> None:
    """Workday start/end need no extra padding, while internal fixed events enforce exact buffer."""
    prefs = SchedulingPreferences(
        timezone="UTC",
        work_start_time=time(9, 0),
        work_end_time=time(12, 0),
        default_buffer_minutes=15,
        max_focus_block_minutes=90,
        min_split_minutes=30,
    )
    fixed_mid = _make_block(
        title="Midday Sync",
        start=_utc(2026, 12, 14, 10, 0),
        end=_utc(2026, 12, 14, 10, 30),
    )
    # 09:00-09:45 (45m, starts cleanly at workday start, ends 15m before fixed_mid)
    # 10:45-12:00 (75m, starts 15m after fixed_mid, ends cleanly at workday end)
    t1 = _make_task(title="Morning Block", duration=45, priority=TaskPriority.HIGH)
    t2 = _make_task(title="Late Morning Block", duration=75, priority=TaskPriority.MEDIUM)

    plan = generate_schedule_plan(
        tasks=[t1, t2],
        existing_blocks=[fixed_mid],
        preferences=prefs,
        horizon_days=1,
        start_from_utc=_utc(2026, 12, 14, 9, 0),
        lead_time_minutes=0,
    )

    assert len(plan.planned_blocks) == 2
    assert plan.planned_blocks[0].start_time == _utc(2026, 12, 14, 9, 0)
    assert plan.planned_blocks[0].end_time == _utc(2026, 12, 14, 9, 45)
    assert plan.planned_blocks[1].start_time == _utc(2026, 12, 14, 10, 45)
    assert plan.planned_blocks[1].end_time == _utc(2026, 12, 14, 12, 0)


def test_repeated_generation_produces_identical_results() -> None:
    """Calling generate_schedule_plan repeatedly with identical inputs is 100% deterministic."""
    prefs = SchedulingPreferences(timezone="America/New_York", default_buffer_minutes=10)
    now = _utc(2026, 12, 14, 14, 0)
    t1 = _make_task(title="Alpha", duration=90, priority=TaskPriority.HIGH, deadline=_utc(2026, 12, 15, 20, 0))
    t2 = _make_task(title="Beta", duration=120, priority=TaskPriority.MEDIUM, splittable=True)
    fixed = _make_block(title="Meeting", start=_utc(2026, 12, 14, 16, 0), end=_utc(2026, 12, 14, 17, 0))

    run_1 = generate_schedule_plan([t1, t2], [fixed], prefs, horizon_days=2, start_from_utc=now)
    run_2 = generate_schedule_plan([t1, t2], [fixed], prefs, horizon_days=2, start_from_utc=now)

    assert run_1 == run_2


def test_default_lead_time_is_five_minutes() -> None:
    """Default generate_schedule_plan enforces a 5-minute lead time for proposal review."""
    prefs = SchedulingPreferences(timezone="UTC", work_start_time=time(9, 0), work_end_time=time(17, 0))
    task = _make_task(title="Reviewable Task", duration=30)
    now = datetime(2026, 12, 14, 9, 20, 15, tzinfo=timezone.utc)

    plan = generate_schedule_plan(
        tasks=[task],
        existing_blocks=[],
        preferences=prefs,
        horizon_days=1,
        start_from_utc=now,
    )

    assert len(plan.planned_blocks) == 1
    # 09:20:15 + 5m = 09:25:15 -> rounded up to 09:26:00
    assert plan.planned_blocks[0].start_time == _utc(2026, 12, 14, 9, 26)
    assert plan.planned_blocks[0].end_time == _utc(2026, 12, 14, 9, 56)


def test_custom_lead_time_respected() -> None:
    """Custom lead_time_minutes shifts the earliest eligible start appropriately."""
    prefs = SchedulingPreferences(timezone="UTC", work_start_time=time(9, 0), work_end_time=time(17, 0))
    task = _make_task(title="Custom Lead", duration=30)
    now = _utc(2026, 12, 14, 10, 0)

    plan = generate_schedule_plan(
        tasks=[task],
        existing_blocks=[],
        preferences=prefs,
        horizon_days=1,
        start_from_utc=now,
        lead_time_minutes=15,
    )

    assert len(plan.planned_blocks) == 1
    assert plan.planned_blocks[0].start_time == _utc(2026, 12, 14, 10, 15)
