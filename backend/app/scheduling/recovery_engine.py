"""Pure Python deterministic Dynamic Schedule Recovery Engine."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from app.models.enums import BlockStatus, BlockType, ProposalActionType, TaskStatus
from app.scheduling.allocator import _ceil_to_minute, generate_schedule_plan
from app.scheduling.conflicts import assert_no_overlaps
from app.scheduling.types import (
    DeadlineRiskWarning,
    ExistingBlock,
    PlannedBlock,
    SchedulingPreferences,
    SchedulingTask,
    UnscheduledTaskInfo,
)


@dataclass(frozen=True)
class InterruptionWindow:
    """Temporary unavailable time window caused by an unexpected interruption."""

    start_time: datetime
    end_time: datetime
    title: str = "Unexpected Interruption"


@dataclass(frozen=True)
class RecoveryProposalItemPlan:
    """Proposed CREATE, MOVE, or CANCEL change produced by recovery planning."""

    action_type: ProposalActionType
    title: str
    task_id: UUID | None = None
    schedule_block_id: UUID | None = None
    previous_start_time: datetime | None = None
    previous_end_time: datetime | None = None
    proposed_start_time: datetime | None = None
    proposed_end_time: datetime | None = None
    reason: str = ""


@dataclass(frozen=True)
class RecoveryPlanResult:
    """Complete deterministic output of a recovery planning run."""

    items: list[RecoveryProposalItemPlan] = field(default_factory=list)
    missed_block_ids: list[UUID] = field(default_factory=list)
    affected_task_ids: list[UUID] = field(default_factory=list)
    unscheduled_tasks: list[UnscheduledTaskInfo] = field(default_factory=list)
    deadline_warnings: list[DeadlineRiskWarning] = field(default_factory=list)
    planning_start_utc: datetime | None = None
    planning_end_utc: datetime | None = None


def detect_missed_blocks(
    existing_blocks: list[ExistingBlock],
    now_utc: datetime,
) -> list[ExistingBlock]:
    """Identify movable planned TASK blocks whose end_time has already passed."""
    return [
        block
        for block in existing_blocks
        if block.is_active
        and not block.is_immovable
        and block.status == BlockStatus.PLANNED
        and block.block_type == BlockType.TASK
        and block.end_time <= now_utc
    ]


def _blocks_overlap(
    start_a: datetime,
    end_a: datetime,
    start_b: datetime,
    end_b: datetime,
) -> bool:
    return start_a < end_b and start_b < end_a


def plan_schedule_recovery(
    tasks: list[SchedulingTask],
    existing_blocks: list[ExistingBlock],
    preferences: SchedulingPreferences,
    *,
    delayed_task_ids: set[UUID] | None = None,
    interruption: InterruptionWindow | None = None,
    include_missed_blocks: bool = True,
    horizon_days: int = 3,
    start_from_utc: datetime | None = None,
    lead_time_minutes: int = 5,
) -> RecoveryPlanResult:
    """Deterministically recover from task delays, interruptions, or missed planned blocks.

    Reuses generate_schedule_plan() for all slot placement while strictly preserving
    completed, in-progress, locked, and fixed-event blocks.
    """
    now_utc = (start_from_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    planning_start_utc = _ceil_to_minute(
        now_utc + timedelta(minutes=lead_time_minutes)
    )

    delayed_ids = set(delayed_task_ids or ())
    active_blocks = [b for b in existing_blocks if b.is_active]

    missed_blocks = (
        detect_missed_blocks(active_blocks, now_utc) if include_missed_blocks else []
    )
    missed_block_ids = {b.id for b in missed_blocks}

    # Find movable future TASK blocks directly impacted by the interruption or delayed tasks
    interrupted_blocks: list[ExistingBlock] = []
    if interruption is not None:
        for block in active_blocks:
            if (
                not block.is_immovable
                and block.id not in missed_block_ids
                and block.block_type == BlockType.TASK
                and _blocks_overlap(
                    block.start_time,
                    block.end_time,
                    interruption.start_time,
                    interruption.end_time,
                )
            ):
                interrupted_blocks.append(block)

    # Also catch any movable future block that now starts in the past/inside lead window
    stale_movable_blocks = [
        block
        for block in active_blocks
        if not block.is_immovable
        and block.id not in missed_block_ids
        and block.block_type == BlockType.TASK
        and block.end_time > now_utc
        and block.start_time < planning_start_utc
    ]

    affected_task_ids: set[UUID] = set(delayed_ids)
    for blk in missed_blocks + interrupted_blocks + stale_movable_blocks:
        if blk.task_id is not None:
            affected_task_ids.add(blk.task_id)

    # Include tasks marked DELAYED in DB even if they currently have no planned block
    for task in tasks:
        if task.status == TaskStatus.DELAYED and task.remaining_duration_minutes > 0:
            affected_task_ids.add(task.id)

    # Movable future TASK blocks belonging to any affected task will be re-planned
    replan_movable_blocks = [
        block
        for block in active_blocks
        if not block.is_immovable
        and block.id not in missed_block_ids
        and block.block_type == BlockType.TASK
        and (
            block in interrupted_blocks
            or block in stale_movable_blocks
            or (block.task_id is not None and block.task_id in affected_task_ids)
        )
    ]
    # Pass 1 (minimal disruption): replan only blocks directly affected by delay/interruption/missed
    def _run_recovery_pass(
        movable_to_replan: list[ExistingBlock],
        extra_task_ids: set[UUID],
    ) -> tuple[list[ExistingBlock], list[ExistingBlock], Any]:
        replan_ids = {b.id for b in movable_to_replan}
        preserved: list[ExistingBlock] = [
            block
            for block in active_blocks
            if block.id not in missed_block_ids and block.id not in replan_ids
        ]
        if interruption is not None:
            preserved.append(
                ExistingBlock(
                    id=UUID(int=0),
                    title=interruption.title,
                    start_time=interruption.start_time,
                    end_time=interruption.end_time,
                    block_type=BlockType.FIXED_EVENT,
                    status=BlockStatus.PLANNED,
                    is_locked=True,
                    task_id=None,
                )
            )

        pass_task_ids = affected_task_ids | extra_task_ids
        candidate_tasks: list[SchedulingTask] = []
        for task in tasks:
            if task.id not in pass_task_ids:
                continue
            if task.status in {TaskStatus.COMPLETED, TaskStatus.CANCELLED}:
                continue
            if task.remaining_duration_minutes <= 0:
                continue
            candidate_tasks.append(
                SchedulingTask(
                    id=task.id,
                    title=task.title,
                    estimated_duration_minutes=task.estimated_duration_minutes,
                    remaining_duration_minutes=task.remaining_duration_minutes,
                    priority=task.priority,
                    status=(
                        TaskStatus.DELAYED
                        if task.status == TaskStatus.DELAYED or task.id in delayed_ids
                        else TaskStatus.TODO
                    ),
                    deadline=task.deadline,
                    splittable=task.splittable,
                    created_at=task.created_at,
                )
            )

        pass_plan = generate_schedule_plan(
            tasks=candidate_tasks,
            existing_blocks=preserved,
            preferences=preferences,
            horizon_days=horizon_days,
            start_from_utc=now_utc,
            lead_time_minutes=lead_time_minutes,
        )
        return movable_to_replan, preserved, pass_plan

    replan_movable_blocks, preserved_blocks, plan = _run_recovery_pass(
        replan_movable_blocks, set()
    )

    # Pass 2 (adaptive displacement): if affected tasks still failed or missed deadlines,
    # also allow shifting other future movable PLANNED TASK blocks (never immovable blocks).
    if plan.unscheduled_tasks or plan.deadline_warnings:
        all_future_movable = [
            block
            for block in active_blocks
            if not block.is_immovable
            and block.id not in missed_block_ids
            and block.block_type == BlockType.TASK
            and block.end_time > now_utc
        ]
        if len(all_future_movable) > len(replan_movable_blocks):
            extra_ids = {
                b.task_id for b in all_future_movable if b.task_id is not None
            }
            cand_replan, cand_preserved, cand_plan = _run_recovery_pass(
                all_future_movable, extra_ids
            )
            # Adopt Pass 2 only if it improves total scheduled minutes or reduces warnings
            if (
                len(cand_plan.unscheduled_tasks) < len(plan.unscheduled_tasks)
                or len(cand_plan.deadline_warnings) < len(plan.deadline_warnings)
                or sum(u.unscheduled_minutes for u in cand_plan.unscheduled_tasks)
                < sum(u.unscheduled_minutes for u in plan.unscheduled_tasks)
            ):
                replan_movable_blocks = cand_replan
                preserved_blocks = cand_preserved
                plan = cand_plan

    # Build proposal items (CANCEL missed blocks; pair old movable blocks -> MOVE/CREATE/CANCEL)
    items: list[RecoveryProposalItemPlan] = []

    for missed in sorted(missed_blocks, key=lambda b: (b.start_time, str(b.id))):
        items.append(
            RecoveryProposalItemPlan(
                action_type=ProposalActionType.CANCEL,
                title=missed.title,
                task_id=missed.task_id,
                schedule_block_id=missed.id,
                previous_start_time=missed.start_time,
                previous_end_time=missed.end_time,
                reason="Planned block was missed and needs rescheduling.",
            )
        )

    old_by_task: dict[UUID, list[ExistingBlock]] = defaultdict(list)
    for blk in sorted(replan_movable_blocks, key=lambda b: (b.start_time, str(b.id))):
        if blk.task_id is not None:
            old_by_task[blk.task_id].append(blk)
        else:
            items.append(
                RecoveryProposalItemPlan(
                    action_type=ProposalActionType.CANCEL,
                    title=blk.title,
                    task_id=None,
                    schedule_block_id=blk.id,
                    previous_start_time=blk.start_time,
                    previous_end_time=blk.end_time,
                    reason="Unlinked task block displaced during recovery.",
                )
            )

    new_by_task: dict[UUID, list[PlannedBlock]] = defaultdict(list)
    for planned in plan.planned_blocks:
        new_by_task[planned.task_id].append(planned)

    all_replan_task_ids = sorted(
        set(old_by_task.keys()) | set(new_by_task.keys()),
        key=str,
    )
    for tid in all_replan_task_ids:
        olds = old_by_task.get(tid, [])
        news = new_by_task.get(tid, [])
        paired_count = min(len(olds), len(news))

        for idx in range(paired_count):
            old_b = olds[idx]
            new_b = news[idx]
            if (
                old_b.start_time == new_b.start_time
                and old_b.end_time == new_b.end_time
            ):
                continue
            items.append(
                RecoveryProposalItemPlan(
                    action_type=ProposalActionType.MOVE,
                    title=new_b.title,
                    task_id=tid,
                    schedule_block_id=old_b.id,
                    previous_start_time=old_b.start_time,
                    previous_end_time=old_b.end_time,
                    proposed_start_time=new_b.start_time,
                    proposed_end_time=new_b.end_time,
                    reason="Rescheduled during dynamic recovery.",
                )
            )

        for new_b in news[paired_count:]:
            items.append(
                RecoveryProposalItemPlan(
                    action_type=ProposalActionType.CREATE,
                    title=new_b.title,
                    task_id=tid,
                    proposed_start_time=new_b.start_time,
                    proposed_end_time=new_b.end_time,
                    reason="Additional focus block created during dynamic recovery.",
                )
            )

        for old_b in olds[paired_count:]:
            items.append(
                RecoveryProposalItemPlan(
                    action_type=ProposalActionType.CANCEL,
                    title=old_b.title,
                    task_id=tid,
                    schedule_block_id=old_b.id,
                    previous_start_time=old_b.start_time,
                    previous_end_time=old_b.end_time,
                    reason="Removed obsolete block after recovery consolidation.",
                )
            )

    # Final hard invariant check on the resulting active schedule + interruption
    assert_no_overlaps(preserved_blocks, plan.planned_blocks)

    return RecoveryPlanResult(
        items=items,
        missed_block_ids=[b.id for b in missed_blocks],
        affected_task_ids=sorted(affected_task_ids, key=str),
        unscheduled_tasks=plan.unscheduled_tasks,
        deadline_warnings=plan.deadline_warnings,
        planning_start_utc=plan.planning_start_utc,
        planning_end_utc=plan.planning_end_utc,
    )
