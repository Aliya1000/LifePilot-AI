"""Deterministic adaptive scheduling allocator (zero AI dependency)."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from uuid import UUID
from zoneinfo import ZoneInfo

from app.core.timezone import validate_iana_timezone
from app.models.enums import BlockType, TaskPriority, TaskStatus
from app.scheduling.conflicts import assert_no_overlaps
from app.scheduling.types import (
    DeadlineRiskWarning,
    ExistingBlock,
    FreeSlot,
    PlannedBlock,
    SchedulePlanResult,
    SchedulingPreferences,
    SchedulingTask,
    UnscheduledTaskInfo,
)

_PRIORITY_RANK = {
    TaskPriority.CRITICAL: 0,
    TaskPriority.HIGH: 1,
    TaskPriority.MEDIUM: 2,
    TaskPriority.LOW: 3,
}

_ELIGIBLE_TASK_STATUSES = {TaskStatus.TODO, TaskStatus.DELAYED}
_MAX_UTC = datetime(9999, 12, 31, 23, 59, tzinfo=timezone.utc)


def _ceil_to_minute(dt: datetime) -> datetime:
    """Round UTC datetime up to the next whole minute so blocks never start in the past."""
    utc_dt = dt.astimezone(timezone.utc)
    if utc_dt.second == 0 and utc_dt.microsecond == 0:
        return utc_dt
    return utc_dt.replace(second=0, microsecond=0) + timedelta(minutes=1)


def _subtract_block_from_slot(slot: FreeSlot, block: ExistingBlock) -> list[FreeSlot]:
    """Subtract an active existing block from a FreeSlot without padding/modifying the block."""
    if block.end_time <= slot.start_time or block.start_time >= slot.end_time:
        return [slot]

    pieces: list[FreeSlot] = []
    if block.start_time > slot.start_time:
        pieces.append(
            FreeSlot(
                start_time=slot.start_time,
                end_time=block.start_time,
                day_key=slot.day_key,
                preceded_by_block=slot.preceded_by_block,
                followed_by_block=True,
            )
        )
    if block.end_time < slot.end_time:
        pieces.append(
            FreeSlot(
                start_time=block.end_time,
                end_time=slot.end_time,
                day_key=slot.day_key,
                preceded_by_block=True,
                followed_by_block=slot.followed_by_block,
            )
        )
    return pieces


def build_free_slots(
    preferences: SchedulingPreferences,
    existing_blocks: list[ExistingBlock],
    planning_start_utc: datetime,
    horizon_days: int,
) -> list[FreeSlot]:
    """Build chronological UTC free slots respecting local timezone working hours."""
    tz_name = validate_iana_timezone(preferences.timezone)
    local_tz = ZoneInfo(tz_name)
    local_start_date = planning_start_utc.astimezone(local_tz).date()

    active_blocks = sorted(
        (b for b in existing_blocks if b.is_active),
        key=lambda b: (b.start_time, b.end_time),
    )

    slots: list[FreeSlot] = []
    for day_offset in range(horizon_days):
        current_date = local_start_date + timedelta(days=day_offset)
        end_date = (
            current_date
            if preferences.work_end_time > preferences.work_start_time
            else current_date + timedelta(days=1)
        )
        local_win_start = datetime.combine(
            current_date, preferences.work_start_time, tzinfo=local_tz
        )
        local_win_end = datetime.combine(
            end_date, preferences.work_end_time, tzinfo=local_tz
        )

        win_start_utc = max(local_win_start.astimezone(timezone.utc), planning_start_utc)
        win_end_utc = local_win_end.astimezone(timezone.utc)
        if win_end_utc <= win_start_utc:
            continue

        day_slots = [
            FreeSlot(
                start_time=win_start_utc,
                end_time=win_end_utc,
                day_key=current_date,
                preceded_by_block=False,
                followed_by_block=False,
            )
        ]

        # Track whether an active block already covered or ended just before win_start_utc
        buffer_delta = timedelta(minutes=preferences.default_buffer_minutes)
        for block in active_blocks:
            if block.start_time <= win_start_utc < block.end_time:
                for ds in day_slots:
                    if ds.start_time == win_start_utc:
                        ds.preceded_by_block = True
            elif (
                preferences.default_buffer_minutes > 0
                and block.end_time <= win_start_utc < block.end_time + buffer_delta
            ):
                min_buffered_start = block.end_time + buffer_delta
                for ds in day_slots:
                    if ds.start_time < min_buffered_start:
                        ds.start_time = min(ds.end_time, min_buffered_start)
                        ds.preceded_by_block = False
            next_day_slots: list[FreeSlot] = []
            for ds in day_slots:
                next_day_slots.extend(_subtract_block_from_slot(ds, block))
            day_slots = next_day_slots

        slots.extend(s for s in day_slots if s.duration_minutes > 0)

    return slots


def rank_tasks_deterministically(
    tasks: list[SchedulingTask],
    planning_start_utc: datetime,
) -> list[SchedulingTask]:
    """Sort eligible tasks deterministically by urgency, priority, deadline, and stable keys.

    Urgency bands:
      0 = deadline slack <= 6 hours (immediate deadline risk)
      1 = CRITICAL priority OR deadline slack <= 24 hours
      2 = remaining tasks with deadlines
      3 = open-ended tasks without deadlines
    """

    def _sort_key(task: SchedulingTask) -> tuple[int, int, datetime, int, datetime, str]:
        if task.deadline is not None:
            slack_minutes = (
                (task.deadline - planning_start_utc).total_seconds() / 60.0
            ) - task.remaining_duration_minutes
            if slack_minutes <= 360:
                urgency_band = 0
            elif task.priority == TaskPriority.CRITICAL or slack_minutes <= 1440:
                urgency_band = 1
            else:
                urgency_band = 2
        else:
            urgency_band = 1 if task.priority == TaskPriority.CRITICAL else 3

        return (
            urgency_band,
            _PRIORITY_RANK[task.priority],
            task.deadline if task.deadline is not None else _MAX_UTC,
            task.remaining_duration_minutes,
            task.created_at,
            str(task.id),
        )

    return sorted(tasks, key=_sort_key)


def _usable_window(
    slot: FreeSlot,
    buffer_minutes: int,
    deadline: datetime | None,
) -> tuple[datetime, datetime] | None:
    """Compute [start, end] inside a slot respecting buffer boundaries and task deadline."""
    buffer_delta = timedelta(minutes=buffer_minutes)
    start = slot.start_time + buffer_delta if slot.preceded_by_block else slot.start_time
    end = slot.end_time - buffer_delta if slot.followed_by_block else slot.end_time

    if deadline is not None and deadline < end:
        end = deadline

    if end <= start:
        return None
    return start, end


def _consume_slot_head(
    slots: list[FreeSlot],
    slot_index: int,
    placed_end: datetime,
    buffer_minutes: int,
) -> None:
    """Advance or remove a FreeSlot after placing a block ending at placed_end."""
    slot = slots[slot_index]
    next_start = placed_end + timedelta(minutes=buffer_minutes)
    if next_start >= slot.end_time:
        slots.pop(slot_index)
    else:
        slot.start_time = next_start
        # The buffer after placed_end is already included in next_start
        slot.preceded_by_block = False


def _choose_chunk_minutes(
    remaining_minutes: int,
    available_minutes: int,
    max_focus_minutes: int,
    min_split_minutes: int,
) -> int | None:
    """Select a valid chunk duration honoring focus limits and minimum split duration."""
    if available_minutes <= 0 or remaining_minutes <= 0:
        return None

    # Allow completing short tasks (< min_split_minutes) in a single block if slot fits
    if remaining_minutes < min_split_minutes:
        return remaining_minutes if available_minutes >= remaining_minutes else None

    if available_minutes < min_split_minutes:
        return None

    target = min(remaining_minutes, available_minutes, max_focus_minutes)

    # Avoid leaving a tiny fragment (< min_split_minutes) when splitting a larger task
    leftover = remaining_minutes - target
    if 0 < leftover < min_split_minutes:
        adjusted = remaining_minutes - min_split_minutes
        if adjusted >= min_split_minutes and adjusted <= available_minutes:
            target = adjusted
        elif available_minutes >= remaining_minutes and remaining_minutes <= max_focus_minutes:
            target = remaining_minutes
        else:
            return None

    if target < min_split_minutes and target != remaining_minutes:
        return None
    return target


def generate_schedule_plan(
    tasks: list[SchedulingTask],
    existing_blocks: list[ExistingBlock],
    preferences: SchedulingPreferences,
    *,
    horizon_days: int = 3,
    start_from_utc: datetime | None = None,
    lead_time_minutes: int = 5,
) -> SchedulePlanResult:
    """Deterministically schedule eligible tasks around existing blocks and preferences."""
    if horizon_days < 1:
        raise ValueError("horizon_days must be at least 1.")
    if lead_time_minutes < 0:
        raise ValueError("lead_time_minutes must be >= 0.")

    anchor_utc = (start_from_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    planning_start_utc = _ceil_to_minute(
        anchor_utc + timedelta(minutes=lead_time_minutes)
    )
    tz_name = validate_iana_timezone(preferences.timezone)
    local_tz = ZoneInfo(tz_name)
    planning_end_local = datetime.combine(
        planning_start_utc.astimezone(local_tz).date() + timedelta(days=horizon_days),
        preferences.work_start_time,
        tzinfo=local_tz,
    )
    planning_end_utc = planning_end_local.astimezone(timezone.utc)

    free_slots = build_free_slots(
        preferences=preferences,
        existing_blocks=existing_blocks,
        planning_start_utc=planning_start_utc,
        horizon_days=horizon_days,
    )

    # Track distinct tasks already occupying each local day to enforce daily_task_limit
    tasks_per_day: dict[date, set[UUID]] = defaultdict(set)
    for block in existing_blocks:
        if block.is_active and block.block_type == BlockType.TASK:
            day_key = block.start_time.astimezone(local_tz).date()
            tasks_per_day[day_key].add(block.task_id or block.id)

    eligible_tasks = [
        t
        for t in tasks
        if t.status in _ELIGIBLE_TASK_STATUSES and t.remaining_duration_minutes > 0
    ]
    ranked_tasks = rank_tasks_deterministically(eligible_tasks, planning_start_utc)

    planned_blocks: list[PlannedBlock] = []
    unscheduled_tasks: list[UnscheduledTaskInfo] = []
    deadline_warnings: list[DeadlineRiskWarning] = []

    for task in ranked_tasks:
        requested = task.remaining_duration_minutes
        remaining = requested
        scheduled_for_task = 0

        if task.deadline is not None and task.deadline <= planning_start_utc:
            reason = "Task deadline has already passed."
            unscheduled_tasks.append(
                UnscheduledTaskInfo(
                    task_id=task.id,
                    title=task.title,
                    requested_minutes=requested,
                    scheduled_minutes=0,
                    unscheduled_minutes=requested,
                    reason=reason,
                )
            )
            deadline_warnings.append(
                DeadlineRiskWarning(
                    task_id=task.id,
                    title=task.title,
                    deadline=task.deadline,
                    unscheduled_minutes=requested,
                    message=f"'{task.title}' cannot be scheduled because its deadline has passed.",
                )
            )
            continue

        if not task.splittable:
            for idx, slot in enumerate(free_slots):
                if (
                    preferences.daily_task_limit is not None
                    and task.id not in tasks_per_day[slot.day_key]
                    and len(tasks_per_day[slot.day_key]) >= preferences.daily_task_limit
                ):
                    continue

                window = _usable_window(
                    slot, preferences.default_buffer_minutes, task.deadline
                )
                if window is None:
                    continue
                u_start, u_end = window
                avail_mins = int((u_end - u_start).total_seconds() // 60)
                if avail_mins < remaining:
                    continue

                block_end = u_start + timedelta(minutes=remaining)
                planned_blocks.append(
                    PlannedBlock(
                        task_id=task.id,
                        title=task.title,
                        start_time=u_start,
                        end_time=block_end,
                    )
                )
                tasks_per_day[slot.day_key].add(task.id)
                _consume_slot_head(
                    free_slots, idx, block_end, preferences.default_buffer_minutes
                )
                scheduled_for_task = remaining
                remaining = 0
                break
        else:
            idx = 0
            while remaining > 0 and idx < len(free_slots):
                slot = free_slots[idx]
                if (
                    preferences.daily_task_limit is not None
                    and task.id not in tasks_per_day[slot.day_key]
                    and len(tasks_per_day[slot.day_key]) >= preferences.daily_task_limit
                ):
                    idx += 1
                    continue

                window = _usable_window(
                    slot, preferences.default_buffer_minutes, task.deadline
                )
                if window is None:
                    idx += 1
                    continue

                u_start, u_end = window
                avail_mins = int((u_end - u_start).total_seconds() // 60)
                chunk_mins = _choose_chunk_minutes(
                    remaining_minutes=remaining,
                    available_minutes=avail_mins,
                    max_focus_minutes=preferences.max_focus_block_minutes,
                    min_split_minutes=preferences.min_split_minutes,
                )
                if chunk_mins is None:
                    idx += 1
                    continue

                block_end = u_start + timedelta(minutes=chunk_mins)
                planned_blocks.append(
                    PlannedBlock(
                        task_id=task.id,
                        title=task.title,
                        start_time=u_start,
                        end_time=block_end,
                    )
                )
                tasks_per_day[slot.day_key].add(task.id)
                _consume_slot_head(
                    free_slots, idx, block_end, preferences.default_buffer_minutes
                )
                scheduled_for_task += chunk_mins
                remaining -= chunk_mins
                # Stay at current idx so additional chunks can use remaining time in the same slot

        if remaining > 0:
            if task.deadline is not None:
                reason = (
                    f"Insufficient available time before deadline "
                    f"({remaining}m remaining unscheduled)."
                )
                deadline_warnings.append(
                    DeadlineRiskWarning(
                        task_id=task.id,
                        title=task.title,
                        deadline=task.deadline,
                        unscheduled_minutes=remaining,
                        message=(
                            f"'{task.title}' could not fit {remaining}m before its deadline."
                        ),
                    )
                )
            elif not task.splittable:
                reason = (
                    f"No contiguous free slot of {remaining}m available within "
                    f"working hours and daily limits."
                )
            else:
                reason = (
                    f"Insufficient free capacity within the {horizon_days}-day "
                    f"planning horizon ({remaining}m remaining)."
                )

            unscheduled_tasks.append(
                UnscheduledTaskInfo(
                    task_id=task.id,
                    title=task.title,
                    requested_minutes=requested,
                    scheduled_minutes=scheduled_for_task,
                    unscheduled_minutes=remaining,
                    reason=reason,
                )
            )

    # Final hard invariant check: zero overlaps across existing active + newly planned blocks
    assert_no_overlaps(existing_blocks, planned_blocks)

    return SchedulePlanResult(
        planned_blocks=planned_blocks,
        unscheduled_tasks=unscheduled_tasks,
        deadline_warnings=deadline_warnings,
        planning_start_utc=planning_start_utc,
        planning_end_utc=planning_end_utc,
    )
