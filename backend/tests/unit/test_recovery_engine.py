"""Unit tests for the pure Python Dynamic Schedule Recovery Engine."""

from datetime import datetime, time, timezone
from uuid import uuid4

from app.models.enums import (
    BlockStatus,
    BlockType,
    ProposalActionType,
    TaskPriority,
    TaskStatus,
)
from app.scheduling.recovery_engine import (
    InterruptionWindow,
    detect_missed_blocks,
    plan_schedule_recovery,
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


def test_delay_recovery_creates_move_and_create_while_preserving_locked_and_completed() -> None:
    """Delaying a task reschedules remaining work into valid future slots without touching immovable blocks."""
    prefs = SchedulingPreferences(
        timezone="UTC",
        work_start_time=time(9, 0),
        work_end_time=time(17, 0),
        default_buffer_minutes=10,
        max_focus_block_minutes=90,
        min_split_minutes=30,
    )
    t_delayed = _task(title="Delayed Lab", remaining=120, priority=TaskPriority.HIGH, status=TaskStatus.DELAYED)
    t_done = _task(title="Done Task", remaining=0, status=TaskStatus.COMPLETED)

    b_done = _block(
        title="Done Block",
        start=_utc(9, 0),
        end=_utc(10, 0),
        task_id=t_done.id,
        status=BlockStatus.COMPLETED,
    )
    b_locked = _block(
        title="Locked Lecture",
        start=_utc(11, 0),
        end=_utc(12, 0),
        block_type=BlockType.FIXED_EVENT,
        is_locked=True,
    )
    # b_old was scheduled 10:00-10:40, but now start_from_utc is 10:00 (+5m lead = 10:05)
    # and b_done ended at 10:00 (+10m buffer = 10:10), leaving 40m (10:10-10:50) + 80m after 12:00!
    b_old = _block(
        title="Delayed Lab",
        start=_utc(10, 0),
        end=_utc(10, 40),
        task_id=t_delayed.id,
        status=BlockStatus.PLANNED,
    )

    plan = plan_schedule_recovery(
        tasks=[t_delayed, t_done],
        existing_blocks=[b_done, b_locked, b_old],
        preferences=prefs,
        delayed_task_ids={t_delayed.id},
        horizon_days=1,
        start_from_utc=_utc(10, 0),
        lead_time_minutes=5,
    )

    # b_done and b_locked must never appear in proposal items
    item_block_ids = {i.schedule_block_id for i in plan.items if i.schedule_block_id}
    assert b_done.id not in item_block_ids
    assert b_locked.id not in item_block_ids

    actions = [i.action_type for i in plan.items]
    assert ProposalActionType.MOVE in actions
    assert ProposalActionType.CREATE in actions
    for item in plan.items:
        if item.proposed_start_time is not None:
            # Must respect b_done 10m buffer (10:10) and never overlap b_locked (11:00-12:00)
            assert item.proposed_start_time >= _utc(10, 10)
            assert not (
                item.proposed_start_time < _utc(12, 10)
                and item.proposed_end_time > _utc(10, 50)
            )


def test_interruption_recovery_displaces_conflicting_blocks_around_window() -> None:
    """An interruption marks that period unavailable and moves affected blocks cleanly."""
    prefs = SchedulingPreferences(
        timezone="UTC",
        work_start_time=time(9, 0),
        work_end_time=time(17, 0),
        default_buffer_minutes=10,
    )
    t1 = _task(title="System Design Prep", remaining=60, priority=TaskPriority.HIGH)
    b1 = _block(title="System Design Prep", start=_utc(11, 0), end=_utc(12, 0), task_id=t1.id)

    interruption = InterruptionWindow(
        start_time=_utc(11, 0),
        end_time=_utc(12, 30),
        title="Emergency Call",
    )

    plan = plan_schedule_recovery(
        tasks=[t1],
        existing_blocks=[b1],
        preferences=prefs,
        interruption=interruption,
        horizon_days=1,
        start_from_utc=_utc(10, 50),
        lead_time_minutes=5,
    )

    assert len(plan.items) == 1
    move_item = plan.items[0]
    assert move_item.action_type == ProposalActionType.MOVE
    assert move_item.schedule_block_id == b1.id
    assert move_item.previous_start_time == _utc(11, 0)
    assert move_item.proposed_start_time >= _utc(12, 40)  # 12:30 interruption + 10m buffer


def test_missed_blocks_detected_cancelled_and_task_rescheduled() -> None:
    """Past-due PLANNED blocks are detected as missed, cancelled in proposal, and rescheduled."""
    prefs = SchedulingPreferences(
        timezone="UTC",
        work_start_time=time(9, 0),
        work_end_time=time(17, 0),
        default_buffer_minutes=10,
    )
    t_missed = _task(title="Missed Study", remaining=60, status=TaskStatus.SCHEDULED)
    b_missed = _block(
        title="Missed Study",
        start=_utc(9, 0),
        end=_utc(10, 0),
        task_id=t_missed.id,
        status=BlockStatus.PLANNED,
    )

    missed = detect_missed_blocks([b_missed], now_utc=_utc(11, 0))
    assert [b.id for b in missed] == [b_missed.id]

    plan = plan_schedule_recovery(
        tasks=[t_missed],
        existing_blocks=[b_missed],
        preferences=prefs,
        include_missed_blocks=True,
        horizon_days=1,
        start_from_utc=_utc(11, 0),
        lead_time_minutes=5,
    )

    assert b_missed.id in plan.missed_block_ids
    # Note: missed block is paired into a MOVE (or CANCEL + CREATE); here paired_count=0 because
    # missed blocks are explicitly cancelled and a fresh future block is created!
    cancel_items = [i for i in plan.items if i.action_type == ProposalActionType.CANCEL]
    create_items = [i for i in plan.items if i.action_type == ProposalActionType.CREATE]
    assert len(cancel_items) == 1
    assert cancel_items[0].schedule_block_id == b_missed.id
    assert len(create_items) == 1
    assert create_items[0].proposed_start_time == _utc(11, 5)


def test_recovery_displacement_protects_urgent_deadline_over_low_priority() -> None:
    """If an urgent delayed task cannot fit otherwise, low-priority future movable block shifts."""
    prefs = SchedulingPreferences(
        timezone="UTC",
        work_start_time=time(9, 0),
        work_end_time=time(15, 0),
        default_buffer_minutes=10,
    )
    t_urgent = _task(
        title="Urgent Viva",
        remaining=60,
        priority=TaskPriority.CRITICAL,
        status=TaskStatus.DELAYED,
        deadline=_utc(13, 0),
    )
    t_low = _task(
        title="Low Priority Reading",
        remaining=60,
        priority=TaskPriority.LOW,
        status=TaskStatus.SCHEDULED,
    )
    # Urgent delayed task needs 60m before 13:00; Low priority currently sits in 11:00-12:00,
    # while 10:00-11:00 is locked!
    b_locked = _block(
        title="Locked Class",
        start=_utc(10, 0),
        end=_utc(11, 0),
        block_type=BlockType.FIXED_EVENT,
        is_locked=True,
    )
    b_low = _block(
        title="Low Priority Reading",
        start=_utc(11, 10),
        end=_utc(12, 10),
        task_id=t_low.id,
    )

    plan = plan_schedule_recovery(
        tasks=[t_urgent, t_low],
        existing_blocks=[b_locked, b_low],
        preferences=prefs,
        delayed_task_ids={t_urgent.id},
        horizon_days=1,
        start_from_utc=_utc(10, 0),
        lead_time_minutes=5,
    )

    assert plan.unscheduled_tasks == []
    assert plan.deadline_warnings == []
    urgent_items = [i for i in plan.items if i.task_id == t_urgent.id]
    low_items = [i for i in plan.items if i.task_id == t_low.id]
    assert len(urgent_items) == 1
    assert urgent_items[0].proposed_end_time <= _utc(13, 0)
    assert len(low_items) == 1
    assert low_items[0].action_type == ProposalActionType.MOVE
    assert low_items[0].proposed_start_time >= urgent_items[0].proposed_end_time


def test_recovery_reports_unschedulable_and_deadline_warnings() -> None:
    """Impossible recovery still reports unscheduled minutes and deadline warnings clearly."""
    prefs = SchedulingPreferences(
        timezone="UTC",
        work_start_time=time(9, 0),
        work_end_time=time(12, 0),
        default_buffer_minutes=10,
    )
    t_impossible = _task(
        title="Massive Report",
        remaining=240,
        priority=TaskPriority.HIGH,
        status=TaskStatus.DELAYED,
        deadline=_utc(12, 0),
    )

    plan = plan_schedule_recovery(
        tasks=[t_impossible],
        existing_blocks=[],
        preferences=prefs,
        delayed_task_ids={t_impossible.id},
        horizon_days=1,
        start_from_utc=_utc(11, 0),
        lead_time_minutes=5,
    )

    assert len(plan.unscheduled_tasks) == 1
    assert plan.unscheduled_tasks[0].unscheduled_minutes > 0
    assert len(plan.deadline_warnings) == 1
