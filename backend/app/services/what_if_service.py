"""Strictly read-only service for in-memory What-If Schedule Simulation."""

from datetime import timedelta
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.task import Task
from app.models.user_preference import UserPreference
from app.scheduling.recovery_engine import InterruptionWindow
from app.scheduling.simulator import (
    WhatIfHypotheticalTask,
    WhatIfSimulationResult,
    WhatIfTaskOverride,
    simulate_what_if_schedule,
)
from app.schemas.what_if import WhatIfSimulateRequest
from app.services.schedule_service import (
    _to_existing_block,
    _to_scheduling_preferences,
    _to_scheduling_task,
    list_schedule_blocks,
)


def run_what_if_simulation(
    db: Session,
    user_id: UUID,
    payload: WhatIfSimulateRequest,
) -> WhatIfSimulationResult:
    """Load user's schedule read-only and run an in-memory What-If simulation.

    NEVER modifies database records or creates schedule blocks or proposals.
    """
    pref = db.execute(
        select(UserPreference).where(UserPreference.user_id == user_id)
    ).scalar_one_or_none()

    all_tasks = list(
        db.execute(select(Task).where(Task.user_id == user_id)).scalars().all()
    )
    owned_task_ids = {task.id for task in all_tasks}

    for override in payload.task_overrides:
        if override.task_id not in owned_task_ids:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="One or more overridden tasks were not found.",
            )

    existing_blocks = list_schedule_blocks(db, user_id)

    overrides = [
        WhatIfTaskOverride(
            task_id=ov.task_id,
            remaining_duration_minutes=ov.remaining_duration_minutes,
            deadline=ov.deadline,
            clear_deadline=ov.clear_deadline,
            priority=ov.priority,
            splittable=ov.splittable,
            exclude_from_schedule=ov.exclude_from_schedule,
        )
        for ov in payload.task_overrides
    ]

    hypothetical_tasks = [
        WhatIfHypotheticalTask(
            id=uuid4(),
            title=hyp.title,
            duration_minutes=hyp.duration_minutes,
            priority=hyp.priority,
            deadline=hyp.deadline,
            splittable=hyp.splittable,
        )
        for hyp in payload.hypothetical_tasks
    ]

    interruptions = [
        InterruptionWindow(
            start_time=intr.start_time,
            end_time=intr.start_time + timedelta(minutes=intr.duration_minutes),
            title=intr.title,
        )
        for intr in payload.interruptions
    ]

    return simulate_what_if_schedule(
        tasks=[_to_scheduling_task(t) for t in all_tasks],
        existing_blocks=[_to_existing_block(b) for b in existing_blocks],
        preferences=_to_scheduling_preferences(pref),
        task_overrides=overrides,
        hypothetical_tasks=hypothetical_tasks,
        interruptions=interruptions,
        replan_movable_blocks=payload.replan_movable_blocks,
        horizon_days=payload.horizon_days,
        lead_time_minutes=get_settings().schedule_lead_time_minutes,
    )
