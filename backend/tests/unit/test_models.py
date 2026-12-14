"""Tests for all seven SQLAlchemy 2.0 ORM models, constraints, and relationships."""

import uuid
from datetime import datetime, time, timedelta, timezone

from sqlalchemy import DateTime, Uuid

import app.models  # noqa: F401
from app.core.database import Base
from app.models import (
    BlockStatus,
    BlockType,
    ProposalActionType,
    ProposalStatus,
    ProposalType,
    ScheduleBlock,
    ScheduleProposal,
    ScheduleProposalItem,
    Task,
    TaskLog,
    TaskLogAction,
    TaskPriority,
    TaskStatus,
    User,
    UserPreference,
)


def test_all_seven_tables_registered() -> None:
    """Base.metadata must contain exactly the seven approved tables."""
    expected_tables = {
        "users",
        "user_preferences",
        "tasks",
        "schedule_blocks",
        "schedule_proposals",
        "schedule_proposal_items",
        "task_logs",
    }
    assert set(Base.metadata.tables.keys()) == expected_tables


def test_all_primary_keys_are_uuid() -> None:
    """Every model primary key must use SQLAlchemy Uuid(as_uuid=True)."""
    for table in Base.metadata.tables.values():
        pk_columns = list(table.primary_key.columns)
        assert len(pk_columns) == 1
        assert isinstance(pk_columns[0].type, Uuid)


def test_all_datetime_columns_use_utc_timezone() -> None:
    """All timestamp, deadline, and schedule time columns must be timezone-aware."""
    for table in Base.metadata.tables.values():
        for column in table.columns:
            if isinstance(column.type, DateTime):
                assert column.type.timezone is True, (
                    f"{table.name}.{column.name} must have timezone=True"
                )


def test_expected_indexes_and_unique_constraints() -> None:
    """Key lookup indexes and uniqueness constraints must exist."""
    users_indexes = {idx.name: idx for idx in User.__table__.indexes}
    assert users_indexes["ix_users_email"].unique is True

    pref_indexes = {idx.name: idx for idx in UserPreference.__table__.indexes}
    assert pref_indexes["ix_user_preferences_user_id"].unique is True

    task_indexes = {idx.name for idx in Task.__table__.indexes}
    assert {"ix_tasks_user_id", "ix_tasks_deadline", "ix_tasks_user_deadline"} <= task_indexes

    block_indexes = {idx.name for idx in ScheduleBlock.__table__.indexes}
    assert {
        "ix_schedule_blocks_user_id",
        "ix_schedule_blocks_start_time",
        "ix_schedule_blocks_end_time",
        "ix_schedule_blocks_user_time",
    } <= block_indexes


def test_model_relationships_wiring() -> None:
    """Verify Python-level ORM relationships connect all seven models cleanly."""
    now = datetime.now(timezone.utc)
    user = User(
        id=uuid.uuid4(),
        name="Test Student",
        email="student@example.com",
        password_hash="hashed_secret",
    )
    preference = UserPreference(
        user=user,
        timezone="UTC",
        work_start_time=time(9, 0),
        work_end_time=time(21, 0),
        default_buffer_minutes=10,
        max_focus_block_minutes=90,
        min_split_minutes=30,
    )
    task = Task(
        id=uuid.uuid4(),
        user=user,
        title="Finish OS Lab Report",
        description="Complete memory management section",
        deadline=now,
        estimated_duration_minutes=120,
        remaining_duration_minutes=120,
        priority=TaskPriority.HIGH,
        status=TaskStatus.TODO,
    )
    block = ScheduleBlock(
        id=uuid.uuid4(),
        user=user,
        task=task,
        title="OS Lab Focus Block",
        start_time=now,
        end_time=now + timedelta(hours=1),
        block_type=BlockType.TASK,
        status=BlockStatus.PLANNED,
    )
    proposal = ScheduleProposal(
        id=uuid.uuid4(),
        user=user,
        title="Shift afternoon block",
        proposal_type=ProposalType.RECOVERY,
        status=ProposalStatus.PENDING,
    )
    proposal_item = ScheduleProposalItem(
        proposal=proposal,
        schedule_block=block,
        task=task,
        action_type=ProposalActionType.MOVE,
        title="OS Lab Focus Block",
        previous_start_time=now,
        proposed_start_time=now,
    )
    log = TaskLog(
        user=user,
        task=task,
        action_type=TaskLogAction.CREATED,
        details="Task created",
    )

    assert user.preference is preference
    assert preference.user is user
    assert task in user.tasks
    assert block in user.schedule_blocks
    assert block in task.schedule_blocks
    assert proposal in user.schedule_proposals
    assert proposal_item in proposal.items
    assert proposal_item in block.proposal_items
    assert log in user.task_logs
    assert log in task.task_logs
