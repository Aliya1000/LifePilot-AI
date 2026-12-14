"""Shared Python enums used across LifePilot AI database models."""

from enum import Enum


class TaskPriority(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class TaskStatus(str, Enum):
    TODO = "TODO"
    SCHEDULED = "SCHEDULED"
    IN_PROGRESS = "IN_PROGRESS"
    DELAYED = "DELAYED"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class BlockType(str, Enum):
    TASK = "TASK"
    FIXED_EVENT = "FIXED_EVENT"
    BREAK = "BREAK"
    EXTERNAL_CALENDAR = "EXTERNAL_CALENDAR"


class BlockStatus(str, Enum):
    PLANNED = "PLANNED"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    MISSED = "MISSED"
    CANCELLED = "CANCELLED"


class ProposalType(str, Enum):
    INITIAL_PLAN = "INITIAL_PLAN"
    ADAPTIVE_RESCHEDULE = "ADAPTIVE_RESCHEDULE"
    RECOVERY = "RECOVERY"
    WHAT_IF_COMMIT = "WHAT_IF_COMMIT"


class ProposalStatus(str, Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"


class ProposalActionType(str, Enum):
    CREATE = "CREATE"
    MOVE = "MOVE"
    CANCEL = "CANCEL"


class TaskLogAction(str, Enum):
    CREATED = "CREATED"
    STARTED = "STARTED"
    PAUSED = "PAUSED"
    INTERRUPTED = "INTERRUPTED"
    DELAYED = "DELAYED"
    COMPLETED = "COMPLETED"
    SKIPPED = "SKIPPED"
