"""Authenticated Dynamic Schedule Recovery endpoints."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.scheduling.recovery_engine import RecoveryPlanResult
from app.schemas.recovery import (
    InterruptionRequest,
    RecoveryAnalyzeRequest,
    RecoveryProposalResponse,
    RecoveryStatusResponse,
    TaskDelayRequest,
)
from app.schemas.schedule import (
    DeadlineRiskWarningResponse,
    ScheduleBlockResponse,
    ScheduleProposalResponse,
    UnscheduledTaskResponse,
)
from app.schemas.task import TaskResponse
from app.services import recovery_service

router = APIRouter(prefix="/recovery", tags=["Recovery"])


def _build_recovery_response(
    proposal,
    plan: RecoveryPlanResult,
) -> RecoveryProposalResponse:
    return RecoveryProposalResponse(
        proposal=ScheduleProposalResponse.model_validate(proposal) if proposal else None,
        missed_block_ids=plan.missed_block_ids,
        affected_task_ids=plan.affected_task_ids,
        unscheduled_tasks=[
            UnscheduledTaskResponse(
                task_id=u.task_id,
                title=u.title,
                requested_minutes=u.requested_minutes,
                scheduled_minutes=u.scheduled_minutes,
                unscheduled_minutes=u.unscheduled_minutes,
                reason=u.reason,
            )
            for u in plan.unscheduled_tasks
        ],
        deadline_warnings=[
            DeadlineRiskWarningResponse(
                task_id=w.task_id,
                title=w.title,
                deadline=w.deadline,
                unscheduled_minutes=w.unscheduled_minutes,
                message=w.message,
            )
            for w in plan.deadline_warnings
        ],
        planning_start_utc=plan.planning_start_utc,
        planning_end_utc=plan.planning_end_utc,
    )


@router.get(
    "/status",
    response_model=RecoveryStatusResponse,
    status_code=status.HTTP_200_OK,
)
def get_recovery_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecoveryStatusResponse:
    """View missed planned blocks, delayed tasks, and pending recovery proposals."""
    missed_blocks, delayed_tasks, pending_proposals = (
        recovery_service.get_recovery_status(db, current_user.id)
    )
    return RecoveryStatusResponse(
        missed_blocks=[ScheduleBlockResponse.model_validate(b) for b in missed_blocks],
        delayed_tasks=[TaskResponse.model_validate(t) for t in delayed_tasks],
        pending_recovery_proposals=[
            ScheduleProposalResponse.model_validate(p) for p in pending_proposals
        ],
    )


@router.post(
    "/delay",
    response_model=RecoveryProposalResponse,
    status_code=status.HTTP_200_OK,
)
def report_task_delay(
    payload: TaskDelayRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecoveryProposalResponse:
    """Report a task delay, log it, and create a PENDING recovery proposal."""
    proposal, plan = recovery_service.report_task_delay(db, current_user.id, payload)
    return _build_recovery_response(proposal, plan)


@router.post(
    "/interruption",
    response_model=RecoveryProposalResponse,
    status_code=status.HTTP_200_OK,
)
def report_interruption(
    payload: InterruptionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecoveryProposalResponse:
    """Report an unexpected interruption window and create a PENDING recovery proposal."""
    proposal, plan = recovery_service.report_interruption(db, current_user.id, payload)
    return _build_recovery_response(proposal, plan)


@router.post(
    "/analyze",
    response_model=RecoveryProposalResponse,
    status_code=status.HTTP_200_OK,
)
def analyze_recovery(
    payload: RecoveryAnalyzeRequest = RecoveryAnalyzeRequest(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecoveryProposalResponse:
    """Detect missed planned blocks & delayed tasks and generate a PENDING recovery proposal."""
    proposal, plan = recovery_service.analyze_and_propose_recovery(
        db, current_user.id, payload
    )
    return _build_recovery_response(proposal, plan)
