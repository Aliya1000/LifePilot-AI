"""Authenticated What-If Schedule Simulation endpoint (strictly read-only)."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.schedule import (
    DeadlineRiskWarningResponse,
    ScheduleConflictResponse,
    UnscheduledTaskResponse,
)
from app.schemas.what_if import (
    SimulatedBlockViewResponse,
    SimulationBlockDiffResponse,
    SimulationMetricsResponse,
    WhatIfSimulateRequest,
    WhatIfSimulateResponse,
)
from app.services import what_if_service

router = APIRouter(prefix="/what-if", tags=["What-If Simulation"])


@router.post(
    "/simulate",
    response_model=WhatIfSimulateResponse,
    status_code=status.HTTP_200_OK,
)
def simulate_schedule(
    payload: WhatIfSimulateRequest = WhatIfSimulateRequest(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WhatIfSimulateResponse:
    """Simulate schedule changes purely in memory without modifying DB records."""
    result = what_if_service.run_what_if_simulation(db, current_user.id, payload)
    assert result.metrics is not None
    assert result.planning_start_utc is not None
    assert result.planning_end_utc is not None

    return WhatIfSimulateResponse(
        original_blocks=[
            SimulatedBlockViewResponse(
                block_id=b.block_id,
                task_id=b.task_id,
                title=b.title,
                start_time=b.start_time,
                end_time=b.end_time,
                block_type=b.block_type,
                is_locked=b.is_locked,
                is_immovable=b.is_immovable,
            )
            for b in result.original_blocks
        ],
        simulated_blocks=[
            SimulatedBlockViewResponse(
                block_id=b.block_id,
                task_id=b.task_id,
                title=b.title,
                start_time=b.start_time,
                end_time=b.end_time,
                block_type=b.block_type,
                is_locked=b.is_locked,
                is_immovable=b.is_immovable,
            )
            for b in result.simulated_blocks
        ],
        block_diffs=[
            SimulationBlockDiffResponse(
                status=d.status,
                title=d.title,
                task_id=d.task_id,
                block_id=d.block_id,
                previous_start_time=d.previous_start_time,
                previous_end_time=d.previous_end_time,
                simulated_start_time=d.simulated_start_time,
                simulated_end_time=d.simulated_end_time,
            )
            for d in result.block_diffs
        ],
        metrics=SimulationMetricsResponse(
            original_scheduled_minutes=result.metrics.original_scheduled_minutes,
            simulated_scheduled_minutes=result.metrics.simulated_scheduled_minutes,
            scheduled_minutes_delta=result.metrics.scheduled_minutes_delta,
            original_block_count=result.metrics.original_block_count,
            simulated_block_count=result.metrics.simulated_block_count,
            moved_blocks_count=result.metrics.moved_blocks_count,
            added_blocks_count=result.metrics.added_blocks_count,
            removed_blocks_count=result.metrics.removed_blocks_count,
            original_conflicts_count=result.metrics.original_conflicts_count,
            simulated_conflicts_count=result.metrics.simulated_conflicts_count,
            deadline_warnings_count=result.metrics.deadline_warnings_count,
            unscheduled_tasks_count=result.metrics.unscheduled_tasks_count,
        ),
        conflicts=[
            ScheduleConflictResponse(
                block_a_id=c.block_a_id,
                block_a_title=c.block_a_title,
                block_a_start=c.block_a_start,
                block_a_end=c.block_a_end,
                block_b_id=c.block_b_id,
                block_b_title=c.block_b_title,
                block_b_start=c.block_b_start,
                block_b_end=c.block_b_end,
                overlap_minutes=c.overlap_minutes,
            )
            for c in result.conflicts
        ],
        unscheduled_tasks=[
            UnscheduledTaskResponse(
                task_id=u.task_id,
                title=u.title,
                requested_minutes=u.requested_minutes,
                scheduled_minutes=u.scheduled_minutes,
                unscheduled_minutes=u.unscheduled_minutes,
                reason=u.reason,
            )
            for u in result.unscheduled_tasks
        ],
        deadline_warnings=[
            DeadlineRiskWarningResponse(
                task_id=w.task_id,
                title=w.title,
                deadline=w.deadline,
                unscheduled_minutes=w.unscheduled_minutes,
                message=w.message,
            )
            for w in result.deadline_warnings
        ],
        planning_start_utc=result.planning_start_utc,
        planning_end_utc=result.planning_end_utc,
    )
