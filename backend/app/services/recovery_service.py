"""Database service for Dynamic Schedule Recovery (proposal-first, atomic)."""

from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.models.enums import (
    ProposalStatus,
    ProposalType,
    TaskLogAction,
    TaskStatus,
)
from app.models.schedule_proposal import ScheduleProposal
from app.models.schedule_proposal_item import ScheduleProposalItem
from app.models.task import Task
from app.models.task_log import TaskLog
from app.models.user_preference import UserPreference
from app.scheduling.recovery_engine import (
    InterruptionWindow,
    RecoveryPlanResult,
    detect_missed_blocks,
    plan_schedule_recovery,
)
from app.schemas.recovery import (
    InterruptionRequest,
    RecoveryAnalyzeRequest,
    TaskDelayRequest,
)
from app.services.schedule_service import (
    _to_existing_block,
    _to_scheduling_preferences,
    _to_scheduling_task,
    list_schedule_blocks,
)


def _persist_recovery_proposal(
    db: Session,
    user_id: UUID,
    *,
    title: str,
    plan: RecoveryPlanResult,
) -> ScheduleProposal | None:
    if not plan.items:
        return None

    description = (
        f"Recovery proposal with {len(plan.items)} change(s); "
        f"{len(plan.missed_block_ids)} missed block(s); "
        f"{len(plan.unscheduled_tasks)} unscheduled task(s); "
        f"{len(plan.deadline_warnings)} deadline warning(s)."
    )
    proposal = ScheduleProposal(
        user_id=user_id,
        title=title[:200],
        description=description,
        proposal_type=ProposalType.RECOVERY,
        status=ProposalStatus.PENDING,
    )
    for item in plan.items:
        proposal.items.append(
            ScheduleProposalItem(
                task_id=item.task_id,
                schedule_block_id=item.schedule_block_id,
                action_type=item.action_type,
                title=item.title,
                previous_start_time=item.previous_start_time,
                previous_end_time=item.previous_end_time,
                proposed_start_time=item.proposed_start_time,
                proposed_end_time=item.proposed_end_time,
                reason=item.reason,
            )
        )

    db.add(proposal)
    return proposal


def get_recovery_status(db: Session, user_id: UUID) -> tuple[list, list[Task], list[ScheduleProposal]]:
    """Inspect missed planned blocks, delayed tasks, and pending recovery proposals."""
    now_utc = datetime.now(timezone.utc)
    blocks = list_schedule_blocks(db, user_id)
    missed_ids = {
        b.id
        for b in detect_missed_blocks([_to_existing_block(blk) for blk in blocks], now_utc)
    }
    missed_blocks = [b for b in blocks if b.id in missed_ids]

    delayed_tasks = list(
        db.execute(
            select(Task).where(
                Task.user_id == user_id,
                Task.status == TaskStatus.DELAYED,
            )
        )
        .scalars()
        .all()
    )

    pending_proposals = list(
        db.execute(
            select(ScheduleProposal)
            .options(joinedload(ScheduleProposal.items))
            .where(
                ScheduleProposal.user_id == user_id,
                ScheduleProposal.proposal_type == ProposalType.RECOVERY,
                ScheduleProposal.status == ProposalStatus.PENDING,
            )
            .order_by(ScheduleProposal.created_at.desc())
        )
        .unique()
        .scalars()
        .all()
    )
    return missed_blocks, delayed_tasks, pending_proposals


def report_task_delay(
    db: Session,
    user_id: UUID,
    payload: TaskDelayRequest,
) -> tuple[ScheduleProposal | None, RecoveryPlanResult]:
    """Update task remaining duration, log delay, and propose recovery (no block mutation)."""
    task = db.execute(
        select(Task).where(Task.id == payload.task_id, Task.user_id == user_id)
    ).scalar_one_or_none()
    if task is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found.",
        )

    if task.status in {TaskStatus.COMPLETED, TaskStatus.CANCELLED}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot report delay on a {task.status.value} task.",
        )

    new_remaining = (
        task.remaining_duration_minutes + payload.extra_minutes
        if payload.extra_minutes is not None
        else int(payload.new_remaining_minutes)  # type: ignore[arg-type]
    )
    if new_remaining > 10080:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Updated remaining duration cannot exceed 10080 minutes (7 days).",
        )

    task.remaining_duration_minutes = new_remaining
    task.status = TaskStatus.DELAYED

    db.add(
        TaskLog(
            user_id=user_id,
            task_id=task.id,
            action_type=TaskLogAction.DELAYED,
            logged_minutes=payload.extra_minutes,
            details=payload.reason or f"Updated remaining duration to {new_remaining}m.",
        )
    )

    pref = db.execute(
        select(UserPreference).where(UserPreference.user_id == user_id)
    ).scalar_one_or_none()
    all_tasks = list(
        db.execute(select(Task).where(Task.user_id == user_id)).scalars().all()
    )
    existing_blocks = list_schedule_blocks(db, user_id)

    plan = plan_schedule_recovery(
        tasks=[_to_scheduling_task(t) for t in all_tasks],
        existing_blocks=[_to_existing_block(b) for b in existing_blocks],
        preferences=_to_scheduling_preferences(pref),
        delayed_task_ids={task.id},
        horizon_days=payload.horizon_days,
        lead_time_minutes=get_settings().schedule_lead_time_minutes,
    )

    proposal = _persist_recovery_proposal(
        db,
        user_id,
        title=f"Delay Recovery: {task.title}",
        plan=plan,
    )
    db.commit()
    if proposal is not None:
        db.refresh(proposal)
    return proposal, plan


def report_interruption(
    db: Session,
    user_id: UUID,
    payload: InterruptionRequest,
) -> tuple[ScheduleProposal | None, RecoveryPlanResult]:
    """Plan recovery around an unexpected interruption window without mutating schedule_blocks."""
    if payload.affected_task_id is not None:
        task = db.execute(
            select(Task).where(
                Task.id == payload.affected_task_id,
                Task.user_id == user_id,
            )
        ).scalar_one_or_none()
        if task is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Affected task not found.",
            )
        if task.status in {TaskStatus.COMPLETED, TaskStatus.CANCELLED}:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot interrupt a {task.status.value} task.",
            )
        db.add(
            TaskLog(
                user_id=user_id,
                task_id=task.id,
                action_type=TaskLogAction.INTERRUPTED,
                logged_minutes=payload.duration_minutes,
                details=payload.notes or payload.title,
            )
        )

    pref = db.execute(
        select(UserPreference).where(UserPreference.user_id == user_id)
    ).scalar_one_or_none()
    all_tasks = list(
        db.execute(select(Task).where(Task.user_id == user_id)).scalars().all()
    )
    existing_blocks = list_schedule_blocks(db, user_id)

    interruption = InterruptionWindow(
        start_time=payload.start_time,
        end_time=payload.start_time + timedelta(minutes=payload.duration_minutes),
        title=payload.title,
    )
    delayed_ids = (
        {payload.affected_task_id} if payload.affected_task_id is not None else set()
    )

    plan = plan_schedule_recovery(
        tasks=[_to_scheduling_task(t) for t in all_tasks],
        existing_blocks=[_to_existing_block(b) for b in existing_blocks],
        preferences=_to_scheduling_preferences(pref),
        delayed_task_ids=delayed_ids,
        interruption=interruption,
        horizon_days=payload.horizon_days,
        lead_time_minutes=get_settings().schedule_lead_time_minutes,
    )

    proposal = _persist_recovery_proposal(
        db,
        user_id,
        title=f"Interruption Recovery: {payload.title}",
        plan=plan,
    )
    db.commit()
    if proposal is not None:
        db.refresh(proposal)
    return proposal, plan


def analyze_and_propose_recovery(
    db: Session,
    user_id: UUID,
    payload: RecoveryAnalyzeRequest,
) -> tuple[ScheduleProposal | None, RecoveryPlanResult]:
    """Detect missed planned blocks and delayed tasks and create a PENDING recovery proposal."""
    delayed_ids: set[UUID] = set()
    if payload.delayed_task_ids:
        unique_ids = list(dict.fromkeys(payload.delayed_task_ids))
        matched = list(
            db.execute(
                select(Task).where(Task.user_id == user_id, Task.id.in_(unique_ids))
            )
            .scalars()
            .all()
        )
        if len(matched) != len(unique_ids):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="One or more requested tasks were not found.",
            )
        delayed_ids = set(unique_ids)

    pref = db.execute(
        select(UserPreference).where(UserPreference.user_id == user_id)
    ).scalar_one_or_none()
    all_tasks = list(
        db.execute(select(Task).where(Task.user_id == user_id)).scalars().all()
    )
    existing_blocks = list_schedule_blocks(db, user_id)

    plan = plan_schedule_recovery(
        tasks=[_to_scheduling_task(t) for t in all_tasks],
        existing_blocks=[_to_existing_block(b) for b in existing_blocks],
        preferences=_to_scheduling_preferences(pref),
        delayed_task_ids=delayed_ids,
        include_missed_blocks=payload.include_missed_blocks,
        horizon_days=payload.horizon_days,
        lead_time_minutes=get_settings().schedule_lead_time_minutes,
    )

    proposal = _persist_recovery_proposal(
        db,
        user_id,
        title="Adaptive Schedule Recovery Plan",
        plan=plan,
    )
    db.commit()
    if proposal is not None:
        db.refresh(proposal)
    return proposal, plan
