"""Strictly read-only service for the Productivity Intelligence Engine."""

from datetime import date, datetime
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.analytics.engine import (
    compute_productivity_analytics,
    compute_productivity_overview,
)
from app.analytics.types import (
    AnalyticsBlockRecord,
    AnalyticsPreferences,
    AnalyticsProposalRecord,
    AnalyticsTaskLogRecord,
    AnalyticsTaskRecord,
    ProductivityAnalyticsResult,
    ProductivityOverviewResult,
)
from app.models.schedule_block import ScheduleBlock
from app.models.schedule_proposal import ScheduleProposal
from app.models.task import Task
from app.models.task_log import TaskLog
from app.models.user_preference import UserPreference


def _to_analytics_preferences(pref: UserPreference | None) -> AnalyticsPreferences:
    if pref is None:
        return AnalyticsPreferences()
    return AnalyticsPreferences(
        timezone=pref.timezone,
        work_start_time=pref.work_start_time,
        work_end_time=pref.work_end_time,
        default_buffer_minutes=pref.default_buffer_minutes,
        max_focus_block_minutes=pref.max_focus_block_minutes,
        daily_task_limit=pref.daily_task_limit,
    )


def _to_task_record(task: Task) -> AnalyticsTaskRecord:
    return AnalyticsTaskRecord(
        id=task.id,
        title=task.title,
        priority=task.priority,
        status=task.status,
        estimated_duration_minutes=task.estimated_duration_minutes,
        remaining_duration_minutes=task.remaining_duration_minutes,
        splittable=task.splittable,
        deadline=task.deadline,
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


def _to_block_record(block: ScheduleBlock) -> AnalyticsBlockRecord:
    return AnalyticsBlockRecord(
        id=block.id,
        task_id=block.task_id,
        title=block.title,
        start_time=block.start_time,
        end_time=block.end_time,
        block_type=block.block_type,
        status=block.status,
        is_locked=block.is_locked,
    )


def _to_log_record(log: TaskLog) -> AnalyticsTaskLogRecord:
    return AnalyticsTaskLogRecord(
        id=log.id,
        task_id=log.task_id,
        action_type=log.action_type,
        logged_minutes=log.logged_minutes,
        details=log.details,
        created_at=log.created_at,
    )


def _to_proposal_record(proposal: ScheduleProposal) -> AnalyticsProposalRecord:
    actions = tuple(
        (item.task_id, item.action_type) for item in (proposal.items or [])
    )
    return AnalyticsProposalRecord(
        id=proposal.id,
        proposal_type=proposal.proposal_type,
        status=proposal.status,
        created_at=proposal.created_at,
        decision_at=proposal.decision_at,
        task_actions=actions,
    )


def get_productivity_analytics(
    db: Session,
    user_id: UUID,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    timezone_override: str | None = None,
    reference_now_utc: datetime | None = None,
) -> ProductivityAnalyticsResult:
    """Compute complete Productivity Intelligence metrics strictly from owned records."""
    pref = db.execute(
        select(UserPreference).where(UserPreference.user_id == user_id)
    ).scalar_one_or_none()

    tasks = list(
        db.execute(select(Task).where(Task.user_id == user_id)).scalars().all()
    )
    blocks = list(
        db.execute(select(ScheduleBlock).where(ScheduleBlock.user_id == user_id))
        .scalars()
        .all()
    )
    logs = list(
        db.execute(select(TaskLog).where(TaskLog.user_id == user_id)).scalars().all()
    )
    proposals = list(
        db.execute(
            select(ScheduleProposal)
            .options(joinedload(ScheduleProposal.items))
            .where(ScheduleProposal.user_id == user_id)
        )
        .unique()
        .scalars()
        .all()
    )

    try:
        return compute_productivity_analytics(
            tasks=[_to_task_record(t) for t in tasks],
            blocks=[_to_block_record(b) for b in blocks],
            task_logs=[_to_log_record(l) for l in logs],
            proposals=[_to_proposal_record(p) for p in proposals],
            preferences=_to_analytics_preferences(pref),
            timezone_override=timezone_override,
            start_date=start_date,
            end_date=end_date,
            reference_now_utc=reference_now_utc,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


def get_productivity_overview(
    db: Session,
    user_id: UUID,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    timezone_override: str | None = None,
    reference_now_utc: datetime | None = None,
) -> ProductivityOverviewResult:
    """Compute lightweight Productivity Overview KPIs strictly from owned records."""
    analytics = get_productivity_analytics(
        db,
        user_id,
        start_date=start_date,
        end_date=end_date,
        timezone_override=timezone_override,
        reference_now_utc=reference_now_utc,
    )
    return compute_productivity_overview(analytics)
