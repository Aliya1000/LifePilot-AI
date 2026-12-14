"""Authenticated Task CRUD endpoints."""

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.ai.client import (
    AIConfigurationError,
    AIRateLimitError,
    AIServiceError,
    get_task_extraction_client,
)
from app.ai.task_parser import (
    AIResponseValidationError,
    TaskExtractionClient,
    extract_task_draft,
)
from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.enums import TaskPriority, TaskStatus
from app.models.user import User
from app.schemas.ai_task import NaturalLanguageTaskRequest, TaskExtractionResponse
from app.schemas.task import (
    TaskCreate,
    TaskListResponse,
    TaskResponse,
    TaskUpdate,
)
from app.services import task_service

router = APIRouter(prefix="/tasks", tags=["Tasks"])


@router.post(
    "/extract",
    response_model=TaskExtractionResponse,
    status_code=status.HTTP_200_OK,
)
def extract_task_from_natural_language(
    payload: NaturalLanguageTaskRequest,
    current_user: User = Depends(get_current_user),
    ai_client: TaskExtractionClient = Depends(get_task_extraction_client),
) -> TaskExtractionResponse:
    """Extract a reviewable task draft from natural language without saving to the database."""
    user_timezone = (
        current_user.preference.timezone
        if current_user.preference is not None
        else "UTC"
    )
    try:
        return extract_task_draft(
            raw_input=payload.raw_input,
            user_timezone=user_timezone,
            client=ai_client,
        )
    except AIConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except AIRateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
        ) from exc
    except (AIServiceError, AIResponseValidationError) as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc


@router.post(
    "",
    response_model=TaskResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_task(
    payload: TaskCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TaskResponse:
    """Create a new task owned by the authenticated user."""
    task = task_service.create_task(db, current_user.id, payload)
    return TaskResponse.model_validate(task)


@router.get(
    "",
    response_model=TaskListResponse,
    status_code=status.HTTP_200_OK,
)
def list_tasks(
    status_filter: TaskStatus | None = Query(default=None, alias="status"),
    priority: TaskPriority | None = Query(default=None),
    due_before: datetime | None = Query(default=None),
    search: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TaskListResponse:
    """List tasks belonging to the authenticated user with optional filters."""
    normalized_due_before: datetime | None = None
    if due_before is not None:
        if due_before.tzinfo is None or due_before.utcoffset() is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Query parameter 'due_before' must be timezone-aware.",
            )
        normalized_due_before = due_before.astimezone(timezone.utc)

    items, total = task_service.list_tasks(
        db,
        current_user.id,
        status_filter=status_filter,
        priority_filter=priority,
        due_before=normalized_due_before,
        search=search,
        limit=limit,
        offset=offset,
    )
    return TaskListResponse(
        items=[TaskResponse.model_validate(task) for task in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{task_id}",
    response_model=TaskResponse,
    status_code=status.HTTP_200_OK,
)
def get_task(
    task_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TaskResponse:
    """Retrieve a single task owned by the authenticated user."""
    task = task_service.get_user_task(db, current_user.id, task_id)
    return TaskResponse.model_validate(task)


@router.patch(
    "/{task_id}",
    response_model=TaskResponse,
    status_code=status.HTTP_200_OK,
)
def update_task(
    task_id: UUID,
    payload: TaskUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TaskResponse:
    """Partially update a task owned by the authenticated user."""
    task = task_service.update_task(db, current_user.id, task_id, payload)
    return TaskResponse.model_validate(task)


@router.delete(
    "/{task_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_task(
    task_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Delete an unlogged task owned by the authenticated user."""
    task_service.delete_task(db, current_user.id, task_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
