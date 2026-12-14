"""Pure Python in-memory What-If Schedule Simulator (zero database writes)."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from uuid import UUID

from app.models.enums import BlockStatus, BlockType, TaskPriority, TaskStatus
from app.scheduling.allocator import _ceil_to_minute, generate_schedule_plan
from app.scheduling.conflicts import detect_overlaps
from app.scheduling.recovery_engine import InterruptionWindow
from app.scheduling.types import (
    DeadlineRiskWarning,
    ExistingBlock,
    PlannedBlock,
    ScheduleConflict,
    SchedulingPreferences,
    SchedulingTask,
    UnscheduledTaskInfo,
)


class SimulationDiffStatus(str, Enum):
    UNCHANGED = "UNCHANGED"
    MOVED = "MOVED"
    ADDED = "ADDED"
    REMOVED = "REMOVED"


@dataclass(frozen=True)
class WhatIfTaskOverride:
    """In-memory override applied only during simulation."""

    task_id: UUID
    remaining_duration_minutes: int | None = None
    deadline: datetime | None = None
    clear_deadline: bool = False
    priority: TaskPriority | None = None
    splittable: bool | None = None
    exclude_from_schedule: bool = False


@dataclass(frozen=True)
class WhatIfHypotheticalTask:
    """Optional hypothetical task tested only inside the simulation."""

    id: UUID
    title: str
    duration_minutes: int
    priority: TaskPriority = TaskPriority.MEDIUM
    deadline: datetime | None = None
    splittable: bool = True


@dataclass(frozen=True)
class SimulatedBlockView:
    """Unified block representation for comparing baseline vs. simulated schedules."""

    block_id: UUID | None
    task_id: UUID | None
    title: str
    start_time: datetime
    end_time: datetime
    block_type: BlockType
    is_locked: bool
    is_immovable: bool


@dataclass(frozen=True)
class SimulationBlockDiff:
    """Describes how a block changed between the original and simulated schedules."""

    status: SimulationDiffStatus
    title: str
    task_id: UUID | None
    block_id: UUID | None = None
    previous_start_time: datetime | None = None
    previous_end_time: datetime | None = None
    simulated_start_time: datetime | None = None
    simulated_end_time: datetime | None = None


@dataclass(frozen=True)
class SimulationComparisonMetrics:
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


@dataclass(frozen=True)
class WhatIfSimulationResult:
    """Complete side-by-side output of an in-memory What-If simulation."""

    original_blocks: list[SimulatedBlockView] = field(default_factory=list)
    simulated_blocks: list[SimulatedBlockView] = field(default_factory=list)
    block_diffs: list[SimulationBlockDiff] = field(default_factory=list)
    metrics: SimulationComparisonMetrics | None = None
    conflicts: list[ScheduleConflict] = field(default_factory=list)
    unscheduled_tasks: list[UnscheduledTaskInfo] = field(default_factory=list)
    deadline_warnings: list[DeadlineRiskWarning] = field(default_factory=list)
    planning_start_utc: datetime | None = None
    planning_end_utc: datetime | None = None


def _subtract_overlap_from_interval(
    start: datetime,
    end: datetime,
    blocker_start: datetime,
    blocker_end: datetime,
) -> list[tuple[datetime, datetime]]:
    """Trim any portion of [start, end] already covered by an immovable block."""
    if blocker_end <= start or blocker_start >= end:
        return [(start, end)]
    pieces: list[tuple[datetime, datetime]] = []
    if blocker_start > start:
        pieces.append((start, min(end, blocker_start)))
    if blocker_end < end:
        pieces.append((max(start, blocker_end), end))
    return pieces


def _non_overlapping_interruption_blocks(
    interruptions: list[InterruptionWindow],
    immovable_blocks: list[ExistingBlock],
) -> tuple[list[ExistingBlock], list[ScheduleConflict]]:
    """Convert interruptions into non-overlapping allocator blockers while capturing conflicts."""
    interruption_planned = [
        PlannedBlock(
            task_id=UUID(int=0),
            title=intr.title,
            start_time=intr.start_time,
            end_time=intr.end_time,
        )
        for intr in interruptions
    ]
    conflicts = detect_overlaps(immovable_blocks, interruption_planned)

    trimmed_blocks: list[ExistingBlock] = []
    for idx, intr in enumerate(interruptions):
        segments = [(intr.start_time, intr.end_time)]
        for imm in immovable_blocks:
            next_segments: list[tuple[datetime, datetime]] = []
            for seg_start, seg_end in segments:
                next_segments.extend(
                    _subtract_overlap_from_interval(
                        seg_start, seg_end, imm.start_time, imm.end_time
                    )
                )
            segments = next_segments
        # Also trim against already-added interruption segments so no two interruptions collide
        for prev in trimmed_blocks:
            next_segments = []
            for seg_start, seg_end in segments:
                next_segments.extend(
                    _subtract_overlap_from_interval(
                        seg_start, seg_end, prev.start_time, prev.end_time
                    )
                )
            segments = next_segments

        for seg_idx, (seg_start, seg_end) in enumerate(segments):
            if seg_end > seg_start:
                trimmed_blocks.append(
                    ExistingBlock(
                        id=UUID(int=idx * 1000 + seg_idx + 1),
                        title=intr.title,
                        start_time=seg_start,
                        end_time=seg_end,
                        block_type=BlockType.FIXED_EVENT,
                        status=BlockStatus.PLANNED,
                        is_locked=True,
                        task_id=None,
                    )
                )

    return trimmed_blocks, conflicts


def simulate_what_if_schedule(
    tasks: list[SchedulingTask],
    existing_blocks: list[ExistingBlock],
    preferences: SchedulingPreferences,
    *,
    task_overrides: list[WhatIfTaskOverride] | None = None,
    hypothetical_tasks: list[WhatIfHypotheticalTask] | None = None,
    interruptions: list[InterruptionWindow] | None = None,
    replan_movable_blocks: bool = True,
    horizon_days: int = 3,
    start_from_utc: datetime | None = None,
    lead_time_minutes: int = 5,
) -> WhatIfSimulationResult:
    """Run an isolated in-memory What-If simulation and compare against the baseline schedule."""
    now_utc = (start_from_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    planning_start_utc = _ceil_to_minute(now_utc + timedelta(minutes=lead_time_minutes))

    active_blocks = sorted(
        (b for b in existing_blocks if b.is_active),
        key=lambda b: (b.start_time, b.end_time),
    )
    original_conflicts = detect_overlaps(active_blocks)

    overrides_by_id = {ov.task_id: ov for ov in (task_overrides or ())}
    hypothetical_list = list(hypothetical_tasks or ())
    interruption_list = list(interruptions or ())

    # Protect completed, ongoing, locked, and fixed-event blocks unconditionally
    immovable_blocks = [b for b in active_blocks if b.is_immovable]

    if replan_movable_blocks:
        # Future movable PLANNED TASK blocks are candidates for rearrangement
        movable_future_blocks = [
            b
            for b in active_blocks
            if not b.is_immovable
            and b.block_type == BlockType.TASK
            and b.end_time > now_utc
        ]
        # Past movable blocks remain in baseline view, while immovable blocks stay fixed
        preserved_blocks = [
            b for b in active_blocks if b not in movable_future_blocks
        ]
        replan_task_ids_with_blocks = {
            b.task_id for b in movable_future_blocks if b.task_id is not None
        }
    else:
        movable_future_blocks = []
        preserved_blocks = list(active_blocks)
        replan_task_ids_with_blocks = set()

    # Convert interruptions into non-overlapping temporary blockers & collect conflicts
    interruption_blockers, interruption_conflicts = _non_overlapping_interruption_blocks(
        interruption_list,
        preserved_blocks,
    )
    allocator_existing_blocks = preserved_blocks + interruption_blockers

    # Build simulated task list in memory without mutating caller objects
    simulated_tasks: list[SchedulingTask] = []
    for task in tasks:
        if task.status in {TaskStatus.COMPLETED, TaskStatus.CANCELLED}:
            continue
        ov = overrides_by_id.get(task.id)
        if ov is not None and ov.exclude_from_schedule:
            continue

        # Schedule TODO/DELAYED tasks, tasks with overridden fields, or tasks whose
        # future movable blocks were freed for replanning.
        is_eligible_status = task.status in {TaskStatus.TODO, TaskStatus.DELAYED}
        is_replan_scheduled = (
            task.status == TaskStatus.SCHEDULED
            and (task.id in replan_task_ids_with_blocks or ov is not None)
        )
        if not (is_eligible_status or is_replan_scheduled):
            continue

        new_remaining = (
            ov.remaining_duration_minutes
            if ov is not None and ov.remaining_duration_minutes is not None
            else task.remaining_duration_minutes
        )
        if new_remaining <= 0:
            continue

        if ov is not None and ov.clear_deadline:
            new_deadline = None
        elif ov is not None and ov.deadline is not None:
            new_deadline = ov.deadline
        else:
            new_deadline = task.deadline

        simulated_tasks.append(
            SchedulingTask(
                id=task.id,
                title=task.title,
                estimated_duration_minutes=max(task.estimated_duration_minutes, new_remaining),
                remaining_duration_minutes=new_remaining,
                priority=ov.priority if ov is not None and ov.priority is not None else task.priority,
                status=TaskStatus.DELAYED if task.status == TaskStatus.DELAYED else TaskStatus.TODO,
                deadline=new_deadline,
                splittable=(
                    ov.splittable
                    if ov is not None and ov.splittable is not None
                    else task.splittable
                ),
                created_at=task.created_at,
            )
        )

    for hyp in hypothetical_list:
        simulated_tasks.append(
            SchedulingTask(
                id=hyp.id,
                title=hyp.title,
                estimated_duration_minutes=hyp.duration_minutes,
                remaining_duration_minutes=hyp.duration_minutes,
                priority=hyp.priority,
                status=TaskStatus.TODO,
                deadline=hyp.deadline,
                splittable=hyp.splittable,
                created_at=now_utc,
            )
        )

    plan = generate_schedule_plan(
        tasks=simulated_tasks,
        existing_blocks=allocator_existing_blocks,
        preferences=preferences,
        horizon_days=horizon_days,
        start_from_utc=now_utc,
        lead_time_minutes=lead_time_minutes,
    )

    # Assemble baseline vs. simulated block views within [min_view, planning_end_utc]
    horizon_end = plan.planning_end_utc or (planning_start_utc + timedelta(days=horizon_days))
    original_views = [
        SimulatedBlockView(
            block_id=b.id,
            task_id=b.task_id,
            title=b.title,
            start_time=b.start_time,
            end_time=b.end_time,
            block_type=b.block_type,
            is_locked=b.is_locked,
            is_immovable=b.is_immovable,
        )
        for b in active_blocks
        if b.end_time > now_utc and b.start_time < horizon_end
    ]

    simulated_views: list[SimulatedBlockView] = [
        SimulatedBlockView(
            block_id=b.id,
            task_id=b.task_id,
            title=b.title,
            start_time=b.start_time,
            end_time=b.end_time,
            block_type=b.block_type,
            is_locked=b.is_locked,
            is_immovable=b.is_immovable,
        )
        for b in preserved_blocks
        if b.end_time > now_utc and b.start_time < horizon_end
    ]
    for p in plan.planned_blocks:
        simulated_views.append(
            SimulatedBlockView(
                block_id=None,
                task_id=p.task_id,
                title=p.title,
                start_time=p.start_time,
                end_time=p.end_time,
                block_type=BlockType.TASK,
                is_locked=False,
                is_immovable=False,
            )
        )
    simulated_views.sort(key=lambda v: (v.start_time, v.end_time, v.title))

    # Build block-by-block diffs comparing baseline vs. simulated
    diffs: list[SimulationBlockDiff] = []
    preserved_ids = {b.id for b in preserved_blocks}
    for b in active_blocks:
        if b.id in preserved_ids and b.end_time > now_utc and b.start_time < horizon_end:
            diffs.append(
                SimulationBlockDiff(
                    status=SimulationDiffStatus.UNCHANGED,
                    title=b.title,
                    task_id=b.task_id,
                    block_id=b.id,
                    previous_start_time=b.start_time,
                    previous_end_time=b.end_time,
                    simulated_start_time=b.start_time,
                    simulated_end_time=b.end_time,
                )
            )

    old_by_task: dict[UUID, list[ExistingBlock]] = defaultdict(list)
    for b in movable_future_blocks:
        if b.task_id is not None:
            old_by_task[b.task_id].append(b)
        else:
            diffs.append(
                SimulationBlockDiff(
                    status=SimulationDiffStatus.REMOVED,
                    title=b.title,
                    task_id=None,
                    block_id=b.id,
                    previous_start_time=b.start_time,
                    previous_end_time=b.end_time,
                )
            )

    new_by_task: dict[UUID, list[PlannedBlock]] = defaultdict(list)
    for p in plan.planned_blocks:
        new_by_task[p.task_id].append(p)

    moved_count = 0
    added_count = 0
    removed_count = 0

    for tid in sorted(set(old_by_task.keys()) | set(new_by_task.keys()), key=str):
        olds = old_by_task.get(tid, [])
        news = new_by_task.get(tid, [])
        paired = min(len(olds), len(news))

        for i in range(paired):
            ob, nb = olds[i], news[i]
            if ob.start_time == nb.start_time and ob.end_time == nb.end_time:
                diffs.append(
                    SimulationBlockDiff(
                        status=SimulationDiffStatus.UNCHANGED,
                        title=ob.title,
                        task_id=tid,
                        block_id=ob.id,
                        previous_start_time=ob.start_time,
                        previous_end_time=ob.end_time,
                        simulated_start_time=nb.start_time,
                        simulated_end_time=nb.end_time,
                    )
                )
            else:
                moved_count += 1
                diffs.append(
                    SimulationBlockDiff(
                        status=SimulationDiffStatus.MOVED,
                        title=nb.title,
                        task_id=tid,
                        block_id=ob.id,
                        previous_start_time=ob.start_time,
                        previous_end_time=ob.end_time,
                        simulated_start_time=nb.start_time,
                        simulated_end_time=nb.end_time,
                    )
                )

        for nb in news[paired:]:
            added_count += 1
            diffs.append(
                SimulationBlockDiff(
                    status=SimulationDiffStatus.ADDED,
                    title=nb.title,
                    task_id=tid,
                    simulated_start_time=nb.start_time,
                    simulated_end_time=nb.end_time,
                )
            )

        for ob in olds[paired:]:
            removed_count += 1
            diffs.append(
                SimulationBlockDiff(
                    status=SimulationDiffStatus.REMOVED,
                    title=ob.title,
                    task_id=tid,
                    block_id=ob.id,
                    previous_start_time=ob.start_time,
                    previous_end_time=ob.end_time,
                )
            )

    all_conflicts = original_conflicts + interruption_conflicts
    orig_mins = sum(
        int((v.end_time - v.start_time).total_seconds() // 60) for v in original_views
    )
    sim_mins = sum(
        int((v.end_time - v.start_time).total_seconds() // 60) for v in simulated_views
    )

    metrics = SimulationComparisonMetrics(
        original_scheduled_minutes=orig_mins,
        simulated_scheduled_minutes=sim_mins,
        scheduled_minutes_delta=sim_mins - orig_mins,
        original_block_count=len(original_views),
        simulated_block_count=len(simulated_views),
        moved_blocks_count=moved_count,
        added_blocks_count=added_count,
        removed_blocks_count=removed_count,
        original_conflicts_count=len(original_conflicts),
        simulated_conflicts_count=len(all_conflicts),
        deadline_warnings_count=len(plan.deadline_warnings),
        unscheduled_tasks_count=len(plan.unscheduled_tasks),
    )

    return WhatIfSimulationResult(
        original_blocks=original_views,
        simulated_blocks=simulated_views,
        block_diffs=diffs,
        metrics=metrics,
        conflicts=all_conflicts,
        unscheduled_tasks=plan.unscheduled_tasks,
        deadline_warnings=plan.deadline_warnings,
        planning_start_utc=plan.planning_start_utc,
        planning_end_utc=plan.planning_end_utc,
    )
