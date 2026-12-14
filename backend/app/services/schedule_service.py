"""Database service bridging PostgreSQL models and the deterministic scheduling engine."""

from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings

from app.models.enums import (
    BlockStatus,
    BlockType,
    ProposalActionType,
    ProposalStatus,
    ProposalType,
    TaskStatus,
)
from app.models.schedule_block import ScheduleBlock
from app.models.schedule_proposal import ScheduleProposal
from app.models.schedule_proposal_item import ScheduleProposalItem
from app.models.task import Task
from app.models.user_preference import UserPreference
from app.scheduling.allocator import generate_schedule_plan
from app.scheduling.conflicts import (
    SchedulingConflictError,
    assert_no_overlaps,
    detect_overlaps,
)
from app.scheduling.types import (
    ExistingBlock,
    PlannedBlock,
    ScheduleConflict,
    SchedulePlanResult,
    SchedulingPreferences,
    SchedulingTask,
)
from app.schemas.schedule import ScheduleBlockCreate, ScheduleGenerateRequest

_ELIGIBLE_TASK_STATUSES = {TaskStatus.TODO, TaskStatus.DELAYED}


def _to_existing_block(block: ScheduleBlock) -> ExistingBlock:
    return ExistingBlock(
        id=block.id,
        title=block.title,
        start_time=block.start_time,
        end_time=block.end_time,
        block_type=block.block_type,
        status=block.status,
        is_locked=block.is_locked,
        task_id=block.task_id,
    )


def _to_scheduling_task(task: Task) -> SchedulingTask:
    return SchedulingTask(
        id=task.id,
        title=task.title,
        estimated_duration_minutes=task.estimated_duration_minutes,
        remaining_duration_minutes=task.remaining_duration_minutes,
        priority=task.priority,
        status=task.status,
        deadline=task.deadline,
        splittable=task.splittable,
        created_at=task.created_at,
    )


def _to_scheduling_preferences(pref: UserPreference | None) -> SchedulingPreferences:
    if pref is None:
        return SchedulingPreferences()
    return SchedulingPreferences(
        timezone=pref.timezone,
        work_start_time=pref.work_start_time,
        work_end_time=pref.work_end_time,
        default_buffer_minutes=pref.default_buffer_minutes,
        max_focus_block_minutes=pref.max_focus_block_minutes,
        min_split_minutes=pref.min_split_minutes,
        daily_task_limit=pref.daily_task_limit,
    )


def list_schedule_blocks(
    db: Session,
    user_id: UUID,
    *,
    start_after: datetime | None = None,
    end_before: datetime | None = None,
) -> list[ScheduleBlock]:
    """Return committed schedule blocks belonging strictly to user_id."""
    conditions = [ScheduleBlock.user_id == user_id]
    if start_after is not None:
        conditions.append(ScheduleBlock.end_time >= start_after)
    if end_before is not None:
        conditions.append(ScheduleBlock.start_time <= end_before)

    stmt = (
        select(ScheduleBlock)
        .where(*conditions)
        .order_by(ScheduleBlock.start_time.asc())
    )
    return list(db.execute(stmt).scalars().all())


def create_schedule_block(
    db: Session,
    user_id: UUID,
    payload: ScheduleBlockCreate,
) -> ScheduleBlock:
    """Create a committed fixed/locked block after verifying zero overlaps."""
    if payload.task_id is not None:
        owned_task = db.execute(
            select(Task).where(Task.id == payload.task_id, Task.user_id == user_id)
        ).scalar_one_or_none()
        if owned_task is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Referenced task not found.",
            )

    existing_blocks = list_schedule_blocks(db, user_id)
    new_interval = PlannedBlock(
        task_id=payload.task_id or user_id,
        title=payload.title,
        start_time=payload.start_time,
        end_time=payload.end_time,
    )
    try:
        assert_no_overlaps(
            [_to_existing_block(b) for b in existing_blocks],
            [new_interval],
        )
    except SchedulingConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    block = ScheduleBlock(
        user_id=user_id,
        task_id=payload.task_id,
        title=payload.title,
        start_time=payload.start_time,
        end_time=payload.end_time,
        block_type=payload.block_type,
        status=BlockStatus.PLANNED,
        is_locked=payload.is_locked,
    )
    db.add(block)
    db.commit()
    db.refresh(block)
    return block


def delete_schedule_block(db: Session, user_id: UUID, block_id: UUID) -> None:
    """Delete a user's planned block unless it is completed or currently in progress."""
    block = db.execute(
        select(ScheduleBlock).where(
            ScheduleBlock.id == block_id,
            ScheduleBlock.user_id == user_id,
        )
    ).scalar_one_or_none()
    if block is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Schedule block not found.",
        )

    if block.status in {BlockStatus.COMPLETED, BlockStatus.IN_PROGRESS}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot delete a completed or in-progress schedule block.",
        )

    db.delete(block)
    db.commit()


def check_schedule_conflicts(db: Session, user_id: UUID) -> list[ScheduleConflict]:
    """Detect any overlaps among the user's currently active schedule blocks."""
    existing_blocks = list_schedule_blocks(db, user_id)
    return detect_overlaps([_to_existing_block(b) for b in existing_blocks])


def generate_schedule_proposal(
    db: Session,
    user_id: UUID,
    payload: ScheduleGenerateRequest,
) -> tuple[ScheduleProposal | None, SchedulePlanResult]:
    """Run deterministic scheduling and save a PENDING proposal without modifying schedule_blocks."""
    pref = db.execute(
        select(UserPreference).where(UserPreference.user_id == user_id)
    ).scalar_one_or_none()

    if payload.task_ids is not None:
        unique_ids = list(dict.fromkeys(payload.task_ids))
        tasks = list(
            db.execute(
                select(Task).where(Task.user_id == user_id, Task.id.in_(unique_ids))
            )
            .scalars()
            .all()
        )
        if len(tasks) != len(unique_ids):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="One or more requested tasks were not found.",
            )
    else:
        tasks = list(
            db.execute(
                select(Task).where(
                    Task.user_id == user_id,
                    Task.status.in_(list(_ELIGIBLE_TASK_STATUSES)),
                )
            )
            .scalars()
            .all()
        )

    existing_blocks = list_schedule_blocks(db, user_id)
    settings = get_settings()
    plan = generate_schedule_plan(
        tasks=[_to_scheduling_task(t) for t in tasks],
        existing_blocks=[_to_existing_block(b) for b in existing_blocks],
        preferences=_to_scheduling_preferences(pref),
        horizon_days=payload.horizon_days,
        lead_time_minutes=settings.schedule_lead_time_minutes,
    )

    if not plan.planned_blocks:
        return None, plan

    proposal_title = (
        payload.title.strip()
        if payload.title and payload.title.strip()
        else f"Adaptive Schedule Plan ({payload.horizon_days}-day window)"
    )
    description = (
        f"Proposed {len(plan.planned_blocks)} focus block(s); "
        f"{len(plan.unscheduled_tasks)} unscheduled task(s); "
        f"{len(plan.deadline_warnings)} deadline warning(s)."
    )

    proposal = ScheduleProposal(
        user_id=user_id,
        title=proposal_title,
        description=description,
        proposal_type=ProposalType.INITIAL_PLAN,
        status=ProposalStatus.PENDING,
    )
    for planned in plan.planned_blocks:
        proposal.items.append(
            ScheduleProposalItem(
                task_id=planned.task_id,
                action_type=ProposalActionType.CREATE,
                title=planned.title,
                proposed_start_time=planned.start_time,
                proposed_end_time=planned.end_time,
                reason="Scheduled deterministically by priority and deadline urgency.",
            )
        )

    db.add(proposal)
    db.commit()
    db.refresh(proposal)
    return proposal, plan


def list_proposals(
    db: Session,
    user_id: UUID,
    *,
    status_filter: ProposalStatus | None = None,
) -> list[ScheduleProposal]:
    """List schedule proposals belonging strictly to user_id."""
    conditions = [ScheduleProposal.user_id == user_id]
    if status_filter is not None:
        conditions.append(ScheduleProposal.status == status_filter)

    stmt = (
        select(ScheduleProposal)
        .options(joinedload(ScheduleProposal.items))
        .where(*conditions)
        .order_by(ScheduleProposal.created_at.desc())
    )
    return list(db.execute(stmt).unique().scalars().all())


def get_user_proposal(
    db: Session,
    user_id: UUID,
    proposal_id: UUID,
) -> ScheduleProposal:
    """Fetch a single proposal with items owned by user_id; otherwise 404."""
    proposal = db.execute(
        select(ScheduleProposal)
        .options(joinedload(ScheduleProposal.items))
        .where(
            ScheduleProposal.id == proposal_id,
            ScheduleProposal.user_id == user_id,
        )
    ).unique().scalar_one_or_none()
    if proposal is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Schedule proposal not found.",
        )
    return proposal


def approve_proposal(
    db: Session,
    user_id: UUID,
    proposal_id: UUID,
) -> ScheduleProposal:
    """Atomically validate and apply a PENDING proposal (CREATE/MOVE/CANCEL) to schedule_blocks."""
    proposal = get_user_proposal(db, user_id, proposal_id)

    if proposal.status != ProposalStatus.PENDING:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Proposal cannot be approved because its status is {proposal.status.value}.",
        )

    if not proposal.items:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Proposal contains no items to apply.",
        )

    now_utc = datetime.now(timezone.utc)
    existing_blocks = list_schedule_blocks(db, user_id)
    blocks_by_id: dict[UUID, ScheduleBlock] = {b.id: b for b in existing_blocks}

    referenced_task_ids = {
        item.task_id for item in proposal.items if item.task_id is not None
    }
    tasks_by_id: dict[UUID, Task] = {}
    if referenced_task_ids:
        loaded_tasks = (
            db.execute(
                select(Task).where(
                    Task.user_id == user_id,
                    Task.id.in_(list(referenced_task_ids)),
                )
            )
            .scalars()
            .all()
        )
        tasks_by_id = {task.id: task for task in loaded_tasks}

    cancelled_block_ids: set[UUID] = set()
    moved_times_by_block_id: dict[UUID, tuple[datetime, datetime]] = {}
    newly_created_intervals: list[PlannedBlock] = []
    scheduled_task_ids: set[UUID] = set()

    for item in proposal.items:
        if item.task_id is not None:
            task = tasks_by_id.get(item.task_id)
            if task is None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Proposal is stale because a referenced task no longer exists.",
                )
            if item.action_type in {ProposalActionType.CREATE, ProposalActionType.MOVE}:
                if task.status not in (_ELIGIBLE_TASK_STATUSES | {TaskStatus.SCHEDULED}):
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=(
                            f"Proposal is stale because task '{task.title}' is now "
                            f"{task.status.value}."
                        ),
                    )

        if item.action_type in {ProposalActionType.CREATE, ProposalActionType.MOVE}:
            if item.proposed_start_time is None or item.proposed_end_time is None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Proposal item is missing start or end time.",
                )
            if item.proposed_end_time <= item.proposed_start_time:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Proposal item has invalid time order.",
                )
            if item.proposed_start_time <= now_utc:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Proposal is stale because one or more proposed slots are already in the past.",
                )
            if item.task_id is not None:
                task = tasks_by_id[item.task_id]
                if task.deadline is not None and item.proposed_end_time > task.deadline:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=f"Proposal violates deadline for task '{task.title}'.",
                    )
                scheduled_task_ids.add(item.task_id)

        if item.action_type == ProposalActionType.CREATE:
            newly_created_intervals.append(
                PlannedBlock(
                    task_id=item.task_id or user_id,
                    title=item.title,
                    start_time=item.proposed_start_time,  # type: ignore[arg-type]
                    end_time=item.proposed_end_time,  # type: ignore[arg-type]
                )
            )
        elif item.action_type == ProposalActionType.MOVE:
            if item.schedule_block_id is None or item.schedule_block_id not in blocks_by_id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Proposal is stale because a block targeted for MOVE no longer exists.",
                )
            target_block = blocks_by_id[item.schedule_block_id]
            if (
                target_block.status != BlockStatus.PLANNED
                or _to_existing_block(target_block).is_immovable
            ):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Protected or non-planned block '{target_block.title}' cannot be moved.",
                )
            moved_times_by_block_id[target_block.id] = (
                item.proposed_start_time,  # type: ignore[arg-type]
                item.proposed_end_time,  # type: ignore[arg-type]
            )
        elif item.action_type == ProposalActionType.CANCEL:
            if item.schedule_block_id is None or item.schedule_block_id not in blocks_by_id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Proposal is stale because a block targeted for CANCEL no longer exists.",
                )
            target_block = blocks_by_id[item.schedule_block_id]
            if (
                target_block.status != BlockStatus.PLANNED
                or _to_existing_block(target_block).is_immovable
            ):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Protected or non-planned block '{target_block.title}' cannot be cancelled.",
                )
            cancelled_block_ids.add(target_block.id)

    # Simulate post-approval blocks and enforce zero-overlap invariant before writing
    simulated_existing: list[ExistingBlock] = []
    for block in existing_blocks:
        if block.id in cancelled_block_ids:
            continue
        if block.id in moved_times_by_block_id:
            new_start, new_end = moved_times_by_block_id[block.id]
            simulated_existing.append(
                ExistingBlock(
                    id=block.id,
                    title=block.title,
                    start_time=new_start,
                    end_time=new_end,
                    block_type=block.block_type,
                    status=block.status,
                    is_locked=block.is_locked,
                    task_id=block.task_id,
                )
            )
        else:
            simulated_existing.append(_to_existing_block(block))

    try:
        assert_no_overlaps(simulated_existing, newly_created_intervals)
    except SchedulingConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Proposal conflicts with current schedule: {exc}",
        ) from exc

    # Apply all CREATE, MOVE, CANCEL changes atomically in one transaction
    try:
        for item in proposal.items:
            if item.action_type == ProposalActionType.CANCEL:
                target_block = blocks_by_id[item.schedule_block_id]  # type: ignore[index]
                target_block.status = BlockStatus.CANCELLED
            elif item.action_type == ProposalActionType.MOVE:
                target_block = blocks_by_id[item.schedule_block_id]  # type: ignore[index]
                target_block.start_time = item.proposed_start_time  # type: ignore[assignment]
                target_block.end_time = item.proposed_end_time  # type: ignore[assignment]
            elif item.action_type == ProposalActionType.CREATE:
                new_block = ScheduleBlock(
                    user_id=user_id,
                    task_id=item.task_id,
                    title=item.title,
                    start_time=item.proposed_start_time,  # type: ignore[arg-type]
                    end_time=item.proposed_end_time,  # type: ignore[arg-type]
                    block_type=BlockType.TASK,
                    status=BlockStatus.PLANNED,
                    is_locked=False,
                )
                db.add(new_block)
                db.flush()
                item.schedule_block_id = new_block.id

        for tid in scheduled_task_ids:
            if tid in tasks_by_id:
                tasks_by_id[tid].status = TaskStatus.SCHEDULED

        proposal.status = ProposalStatus.APPROVED
        proposal.decision_at = now_utc

        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(proposal)
    return proposal


def reject_proposal(
    db: Session,
    user_id: UUID,
    proposal_id: UUID,
) -> ScheduleProposal:
    """Reject a PENDING proposal without modifying any committed schedule blocks."""
    proposal = get_user_proposal(db, user_id, proposal_id)

    if proposal.status != ProposalStatus.PENDING:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Proposal cannot be rejected because its status is {proposal.status.value}.",
        )

    proposal.status = ProposalStatus.REJECTED
    proposal.decision_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(proposal)
    return proposal
