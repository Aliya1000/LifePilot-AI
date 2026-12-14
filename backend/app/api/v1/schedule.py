"""Authenticated Schedule and Proposal endpoints."""

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.enums import ProposalStatus
from app.models.user import User
from app.schemas.schedule import (
    DeadlineRiskWarningResponse,
    ScheduleBlockCreate,
    ScheduleBlockResponse,
    ScheduleConflictResponse,
    ScheduleGenerateRequest,
    ScheduleGenerateResponse,
    ScheduleProposalResponse,
    UnscheduledTaskResponse,
)
from app.services import schedule_service

schedule_router = APIRouter(prefix="/schedule", tags=["Schedule"])
proposals_router = APIRouter(prefix="/proposals", tags=["Proposals"])


def _normalize_optional_utc(value: datetime | None, param_name: str) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None or value.utcoffset() is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Query parameter '{param_name}' must be timezone-aware.",
        )
    return value.astimezone(timezone.utc)


@schedule_router.get(
    "/blocks",
    response_model=list[ScheduleBlockResponse],
    status_code=status.HTTP_200_OK,
)
def list_schedule_blocks(
    start_after: datetime | None = Query(default=None),
    end_before: datetime | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ScheduleBlockResponse]:
    """List committed schedule blocks belonging to the authenticated user."""
    norm_start = _normalize_optional_utc(start_after, "start_after")
    norm_end = _normalize_optional_utc(end_before, "end_before")
    blocks = schedule_service.list_schedule_blocks(
        db,
        current_user.id,
        start_after=norm_start,
        end_before=norm_end,
    )
    return [ScheduleBlockResponse.model_validate(b) for b in blocks]


@schedule_router.post(
    "/blocks",
    response_model=ScheduleBlockResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_schedule_block(
    payload: ScheduleBlockCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ScheduleBlockResponse:
    """Create a committed fixed/locked block if it does not overlap existing blocks."""
    block = schedule_service.create_schedule_block(db, current_user.id, payload)
    return ScheduleBlockResponse.model_validate(block)


@schedule_router.delete(
    "/blocks/{block_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_schedule_block(
    block_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Delete a planned block owned by the authenticated user."""
    schedule_service.delete_schedule_block(db, current_user.id, block_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@schedule_router.get(
    "/conflicts",
    response_model=list[ScheduleConflictResponse],
    status_code=status.HTTP_200_OK,
)
def get_schedule_conflicts(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ScheduleConflictResponse]:
    """Check for any overlapping active blocks in the user's saved schedule."""
    conflicts = schedule_service.check_schedule_conflicts(db, current_user.id)
    return [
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
        for c in conflicts
    ]


@schedule_router.post(
    "/generate",
    response_model=ScheduleGenerateResponse,
    status_code=status.HTTP_200_OK,
)
def generate_schedule(
    payload: ScheduleGenerateRequest = ScheduleGenerateRequest(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ScheduleGenerateResponse:
    """Generate a PENDING schedule proposal deterministically without modifying schedule_blocks."""
    proposal, plan = schedule_service.generate_schedule_proposal(
        db, current_user.id, payload
    )
    return ScheduleGenerateResponse(
        proposal=ScheduleProposalResponse.model_validate(proposal) if proposal else None,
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


@proposals_router.get(
    "",
    response_model=list[ScheduleProposalResponse],
    status_code=status.HTTP_200_OK,
)
def list_proposals(
    status_filter: ProposalStatus | None = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ScheduleProposalResponse]:
    """List schedule proposals belonging to the authenticated user."""
    proposals = schedule_service.list_proposals(
        db, current_user.id, status_filter=status_filter
    )
    return [ScheduleProposalResponse.model_validate(p) for p in proposals]


@proposals_router.get(
    "/{proposal_id}",
    response_model=ScheduleProposalResponse,
    status_code=status.HTTP_200_OK,
)
def get_proposal(
    proposal_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ScheduleProposalResponse:
    """Retrieve a single schedule proposal owned by the authenticated user."""
    proposal = schedule_service.get_user_proposal(db, current_user.id, proposal_id)
    return ScheduleProposalResponse.model_validate(proposal)


@proposals_router.post(
    "/{proposal_id}/approve",
    response_model=ScheduleProposalResponse,
    status_code=status.HTTP_200_OK,
)
def approve_proposal(
    proposal_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ScheduleProposalResponse:
    """Atomically validate and apply a PENDING proposal to committed schedule_blocks."""
    proposal = schedule_service.approve_proposal(db, current_user.id, proposal_id)
    return ScheduleProposalResponse.model_validate(proposal)


@proposals_router.post(
    "/{proposal_id}/reject",
    response_model=ScheduleProposalResponse,
    status_code=status.HTTP_200_OK,
)
def reject_proposal(
    proposal_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ScheduleProposalResponse:
    """Reject a PENDING proposal without changing committed schedule_blocks."""
    proposal = schedule_service.reject_proposal(db, current_user.id, proposal_id)
    return ScheduleProposalResponse.model_validate(proposal)
