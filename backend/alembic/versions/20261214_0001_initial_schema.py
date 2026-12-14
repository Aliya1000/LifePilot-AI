"""Initial PostgreSQL schema for all seven LifePilot AI tables.

Revision ID: 20261214_0001
Revises:
Create Date: 2026-12-14 12:00:00+00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "20261214_0001"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create initial PostgreSQL tables, constraints, and indexes."""
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "user_preferences",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("work_start_time", sa.Time(), nullable=False),
        sa.Column("work_end_time", sa.Time(), nullable=False),
        sa.Column("default_buffer_minutes", sa.Integer(), nullable=False),
        sa.Column("max_focus_block_minutes", sa.Integer(), nullable=False),
        sa.Column("min_split_minutes", sa.Integer(), nullable=False),
        sa.Column("daily_task_limit", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("default_buffer_minutes >= 0", name="ck_pref_buffer_nonneg"),
        sa.CheckConstraint("max_focus_block_minutes > 0", name="ck_pref_max_focus_pos"),
        sa.CheckConstraint("min_split_minutes > 0", name="ck_pref_min_split_pos"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_user_preferences_user_id",
        "user_preferences",
        ["user_id"],
        unique=True,
    )

    op.create_table(
        "tasks",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("deadline", sa.DateTime(timezone=True), nullable=True),
        sa.Column("estimated_duration_minutes", sa.Integer(), nullable=False),
        sa.Column("remaining_duration_minutes", sa.Integer(), nullable=False),
        sa.Column(
            "priority",
            sa.Enum(
                "LOW",
                "MEDIUM",
                "HIGH",
                "CRITICAL",
                name="taskpriority",
                native_enum=False,
                length=20,
            ),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "TODO",
                "SCHEDULED",
                "IN_PROGRESS",
                "DELAYED",
                "COMPLETED",
                "CANCELLED",
                name="taskstatus",
                native_enum=False,
                length=20,
            ),
            nullable=False,
        ),
        sa.Column("splittable", sa.Boolean(), nullable=False),
        sa.Column("raw_input", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "estimated_duration_minutes > 0",
            name="ck_tasks_estimated_duration_pos",
        ),
        sa.CheckConstraint(
            "remaining_duration_minutes >= 0",
            name="ck_tasks_remaining_duration_nonneg",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_tasks_deadline", "tasks", ["deadline"], unique=False)
    op.create_index("ix_tasks_status", "tasks", ["status"], unique=False)
    op.create_index("ix_tasks_user_id", "tasks", ["user_id"], unique=False)
    op.create_index(
        "ix_tasks_user_deadline",
        "tasks",
        ["user_id", "deadline"],
        unique=False,
    )

    op.create_table(
        "schedule_proposals",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "proposal_type",
            sa.Enum(
                "INITIAL_PLAN",
                "ADAPTIVE_RESCHEDULE",
                "RECOVERY",
                "WHAT_IF_COMMIT",
                name="proposaltype",
                native_enum=False,
                length=30,
            ),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "PENDING",
                "APPROVED",
                "REJECTED",
                "EXPIRED",
                name="proposalstatus",
                native_enum=False,
                length=20,
            ),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("decision_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_schedule_proposals_status",
        "schedule_proposals",
        ["status"],
        unique=False,
    )
    op.create_index(
        "ix_schedule_proposals_user_id",
        "schedule_proposals",
        ["user_id"],
        unique=False,
    )

    op.create_table(
        "schedule_blocks",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("task_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("start_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "block_type",
            sa.Enum(
                "TASK",
                "FIXED_EVENT",
                "BREAK",
                "EXTERNAL_CALENDAR",
                name="blocktype",
                native_enum=False,
                length=30,
            ),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "PLANNED",
                "IN_PROGRESS",
                "COMPLETED",
                "MISSED",
                "CANCELLED",
                name="blockstatus",
                native_enum=False,
                length=20,
            ),
            nullable=False,
        ),
        sa.Column("is_locked", sa.Boolean(), nullable=False),
        sa.Column("external_source", sa.String(length=30), nullable=True),
        sa.Column("external_event_id", sa.String(length=255), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("end_time > start_time", name="ck_schedule_blocks_time_order"),
        sa.ForeignKeyConstraint(["task_id"], ["tasks.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_schedule_blocks_end_time", "schedule_blocks", ["end_time"], unique=False)
    op.create_index(
        "ix_schedule_blocks_external_event_id",
        "schedule_blocks",
        ["external_event_id"],
        unique=False,
    )
    op.create_index(
        "ix_schedule_blocks_start_time",
        "schedule_blocks",
        ["start_time"],
        unique=False,
    )
    op.create_index("ix_schedule_blocks_task_id", "schedule_blocks", ["task_id"], unique=False)
    op.create_index("ix_schedule_blocks_user_id", "schedule_blocks", ["user_id"], unique=False)
    op.create_index(
        "ix_schedule_blocks_user_time",
        "schedule_blocks",
        ["user_id", "start_time", "end_time"],
        unique=False,
    )

    op.create_table(
        "schedule_proposal_items",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("proposal_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("schedule_block_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("task_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column(
            "action_type",
            sa.Enum(
                "CREATE",
                "MOVE",
                "CANCEL",
                name="proposalactiontype",
                native_enum=False,
                length=20,
            ),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("previous_start_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("previous_end_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("proposed_start_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("proposed_end_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reason", sa.String(length=255), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["proposal_id"], ["schedule_proposals.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["schedule_block_id"], ["schedule_blocks.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["task_id"], ["tasks.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_schedule_proposal_items_proposal_id",
        "schedule_proposal_items",
        ["proposal_id"],
        unique=False,
    )
    op.create_index(
        "ix_schedule_proposal_items_schedule_block_id",
        "schedule_proposal_items",
        ["schedule_block_id"],
        unique=False,
    )

    op.create_table(
        "task_logs",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("task_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column(
            "action_type",
            sa.Enum(
                "CREATED",
                "STARTED",
                "PAUSED",
                "INTERRUPTED",
                "DELAYED",
                "COMPLETED",
                "SKIPPED",
                name="tasklogaction",
                native_enum=False,
                length=20,
            ),
            nullable=False,
        ),
        sa.Column("logged_minutes", sa.Integer(), nullable=True),
        sa.Column("details", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["task_id"], ["tasks.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_task_logs_created_at", "task_logs", ["created_at"], unique=False)
    op.create_index("ix_task_logs_task_id", "task_logs", ["task_id"], unique=False)
    op.create_index("ix_task_logs_user_id", "task_logs", ["user_id"], unique=False)
    op.create_index(
        "ix_task_logs_user_created",
        "task_logs",
        ["user_id", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    """Drop initial PostgreSQL tables in reverse dependency order."""
    op.drop_index("ix_task_logs_user_created", table_name="task_logs")
    op.drop_index("ix_task_logs_user_id", table_name="task_logs")
    op.drop_index("ix_task_logs_task_id", table_name="task_logs")
    op.drop_index("ix_task_logs_created_at", table_name="task_logs")
    op.drop_table("task_logs")

    op.drop_index(
        "ix_schedule_proposal_items_schedule_block_id",
        table_name="schedule_proposal_items",
    )
    op.drop_index(
        "ix_schedule_proposal_items_proposal_id",
        table_name="schedule_proposal_items",
    )
    op.drop_table("schedule_proposal_items")

    op.drop_index("ix_schedule_blocks_user_time", table_name="schedule_blocks")
    op.drop_index("ix_schedule_blocks_user_id", table_name="schedule_blocks")
    op.drop_index("ix_schedule_blocks_task_id", table_name="schedule_blocks")
    op.drop_index("ix_schedule_blocks_start_time", table_name="schedule_blocks")
    op.drop_index("ix_schedule_blocks_external_event_id", table_name="schedule_blocks")
    op.drop_index("ix_schedule_blocks_end_time", table_name="schedule_blocks")
    op.drop_table("schedule_blocks")

    op.drop_index("ix_schedule_proposals_user_id", table_name="schedule_proposals")
    op.drop_index("ix_schedule_proposals_status", table_name="schedule_proposals")
    op.drop_table("schedule_proposals")

    op.drop_index("ix_tasks_user_deadline", table_name="tasks")
    op.drop_index("ix_tasks_user_id", table_name="tasks")
    op.drop_index("ix_tasks_status", table_name="tasks")
    op.drop_index("ix_tasks_deadline", table_name="tasks")
    op.drop_table("tasks")

    op.drop_index("ix_user_preferences_user_id", table_name="user_preferences")
    op.drop_table("user_preferences")

    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
