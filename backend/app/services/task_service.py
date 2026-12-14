"""Task CRUD service enforcing strict authenticated user ownership."""

from datetime import datetime
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.enums import TaskPriority, TaskStatus
from app.models.task import Task
from app.models.task_log import TaskLog
from app.schemas.task import TaskCreate, TaskUpdate

_NON_NULLABLE_UPDATE_FIELDS = {
    "title",
    "estimated_duration_minutes",
    "remaining_duration_minutes",
    "priority",
    "status",
    "splittable",
}


def create_task(db: Session, user_id: UUID, payload: TaskCreate) -> Task:
    """Create a task owned by user_id, initializing remaining duration if omitted."""
    remaining_minutes = (
        payload.remaining_duration_minutes
        if payload.remaining_duration_minutes is not None
        else payload.estimated_duration_minutes
    )

    task = Task(
        user_id=user_id,
        title=payload.title,
        description=payload.description,
        deadline=payload.deadline,
        estimated_duration_minutes=payload.estimated_duration_minutes,
        remaining_duration_minutes=remaining_minutes,
        priority=payload.priority,
        status=payload.status,
        splittable=payload.splittable,
        raw_input=payload.raw_input,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def list_tasks(
    db: Session,
    user_id: UUID,
    *,
    status_filter: TaskStatus | None = None,
    priority_filter: TaskPriority | None = None,
    due_before: datetime | None = None,
    search: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[Task], int]:
    """Return paginated tasks belonging strictly to user_id plus matching total."""
    conditions = [Task.user_id == user_id]

    if status_filter is not None:
        conditions.append(Task.status == status_filter)
    if priority_filter is not None:
        conditions.append(Task.priority == priority_filter)
    if due_before is not None:
        conditions.append(Task.deadline.is_not(None))
        conditions.append(Task.deadline <= due_before)
    if search is not None and search.strip():
        pattern = f"%{search.strip()}%"
        conditions.append(
            or_(Task.title.ilike(pattern), Task.description.ilike(pattern))
        )

    total = db.execute(
        select(func.count(Task.id)).where(*conditions)
    ).scalar_one()

    stmt = (
        select(Task)
        .where(*conditions)
        .order_by(Task.deadline.asc().nulls_last(), Task.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    tasks = list(db.execute(stmt).scalars().all())
    return tasks, int(total)


def get_user_task(db: Session, user_id: UUID, task_id: UUID) -> Task:
    """Fetch a single task by ID only if it belongs to user_id; otherwise 404."""
    task = db.execute(
        select(Task).where(Task.id == task_id, Task.user_id == user_id)
    ).scalar_one_or_none()
    if task is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found.",
        )
    return task


def update_task(
    db: Session,
    user_id: UUID,
    task_id: UUID,
    payload: TaskUpdate,
) -> Task:
    """Partially update only explicitly provided fields on an owned task."""
    task = get_user_task(db, user_id, task_id)
    updates = payload.model_dump(exclude_unset=True)

    for field_name, value in updates.items():
        if field_name in _NON_NULLABLE_UPDATE_FIELDS and value is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Field '{field_name}' cannot be null.",
            )
        setattr(task, field_name, value)

    db.commit()
    db.refresh(task)
    return task


def delete_task(db: Session, user_id: UUID, task_id: UUID) -> None:
    """Delete an owned task only if it has no historical TaskLog records."""
    task = get_user_task(db, user_id, task_id)

    has_logs = db.execute(
        select(TaskLog.id)
        .where(TaskLog.task_id == task.id, TaskLog.user_id == user_id)
        .limit(1)
    ).scalar_one_or_none()
    if has_logs is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot delete task with historical task logs; mark its status as CANCELLED instead.",
        )

    db.delete(task)
    db.commit()
