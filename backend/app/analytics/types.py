"""Dataclass types for the pure Python Productivity Intelligence Engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time
from enum import Enum
from uuid import UUID

from app.models.enums import (
    BlockStatus,
    BlockType,
    ProposalActionType,
    ProposalStatus,
    ProposalType,
    TaskLogAction,
    TaskPriority,
    TaskStatus,
)


class MetricStatus(str, Enum):
    """Availability state distinguishing real zeros from missing/unrecorded data."""

    AVAILABLE = "AVAILABLE"
    PARTIAL = "PARTIAL"
    UNAVAILABLE = "UNAVAILABLE"


@dataclass(frozen=True)
class AnalyticsPreferences:
    """User scheduling preferences relevant to timezone-aware reporting and insights."""

    timezone: str = "UTC"
    work_start_time: time = time(9, 0)
    work_end_time: time = time(21, 0)
    default_buffer_minutes: int = 10
    max_focus_block_minutes: int = 90
    daily_task_limit: int | None = None


@dataclass(frozen=True)
class AnalyticsTaskRecord:
    """Immutable snapshot of a Task row for pure analytics calculations."""

    id: UUID
    title: str
    priority: TaskPriority
    status: TaskStatus
    estimated_duration_minutes: int
    remaining_duration_minutes: int
    splittable: bool
    deadline: datetime | None
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class AnalyticsBlockRecord:
    """Immutable snapshot of a ScheduleBlock row for pure analytics calculations."""

    id: UUID
    task_id: UUID | None
    title: str
    start_time: datetime
    end_time: datetime
    block_type: BlockType
    status: BlockStatus
    is_locked: bool


@dataclass(frozen=True)
class AnalyticsTaskLogRecord:
    """Immutable snapshot of a TaskLog row for pure analytics calculations."""

    id: UUID
    task_id: UUID
    action_type: TaskLogAction
    logged_minutes: int | None
    details: str | None
    created_at: datetime


@dataclass(frozen=True)
class AnalyticsProposalRecord:
    """Immutable snapshot of a ScheduleProposal and its task move/cancel counts."""

    id: UUID
    proposal_type: ProposalType
    status: ProposalStatus
    created_at: datetime
    decision_at: datetime | None
    task_actions: tuple[tuple[UUID | None, ProposalActionType], ...] = ()


@dataclass(frozen=True)
class RateMetric:
    """Percentage metric paired with explicit availability and counts."""

    value: float | None
    available: bool
    numerator: int
    denominator: int
    unavailable_reason: str | None = None


@dataclass(frozen=True)
class OptionalDurationMetric:
    """Duration statistic paired with explicit availability."""

    value_minutes: float | None
    available: bool
    sample_count: int
    unavailable_reason: str | None = None


@dataclass(frozen=True)
class PlannedVsActualSummary:
    """Honest comparison between planned estimates and recorded execution time."""

    status: MetricStatus
    reliable_task_count: int
    total_evaluated_tasks: int
    planned_task_estimated_minutes: int
    planned_schedule_block_minutes: int
    completed_block_minutes: int
    actual_logged_minutes: int | None
    variance_minutes: int | None
    estimation_accuracy_percent: float | None
    limitation_note: str | None = None


@dataclass(frozen=True)
class DelayedOrOverdueTaskInfo:
    """Snapshot of a delayed or overdue task identified from real database records."""

    task_id: UUID
    title: str
    priority: TaskPriority
    status: TaskStatus
    deadline: datetime | None
    estimated_duration_minutes: int
    remaining_duration_minutes: int
    is_delayed: bool
    is_overdue: bool
    overdue_minutes: int | None
    delay_logs_count: int
    extra_delayed_minutes: int


@dataclass(frozen=True)
class PostponedTaskInfo:
    """Task showing repeated postponements across missed blocks, logs, and reschedules."""

    task_id: UUID
    title: str
    priority: TaskPriority
    status: TaskStatus
    missed_blocks_count: int
    delay_logs_count: int
    interruption_or_skip_logs_count: int
    rescheduled_moves_count: int
    total_postponements: int


@dataclass(frozen=True)
class PriorityBreakdown:
    """Completion breakdown for a single task priority tier."""

    priority: TaskPriority
    total_tasks: int
    completed_tasks: int
    completion_rate: RateMetric


@dataclass(frozen=True)
class TimeWindowProductivity:
    """Completed work grouped by local time-of-day window."""

    window_name: str
    label: str
    completed_events: int
    completed_focus_minutes: int


@dataclass(frozen=True)
class DailyProductivityPoint:
    """Per-day productivity rollup in the user's local timezone."""

    date: date
    completed_tasks: int
    completed_blocks: int
    missed_blocks: int
    planned_focus_minutes: int
    completed_focus_minutes: int
    delay_logs: int
    interruption_logs: int
    block_completion_rate: RateMetric


@dataclass(frozen=True)
class WeeklyProductivityPoint:
    """Per-ISO-week productivity rollup in the user's local timezone."""

    iso_year: int
    iso_week: int
    week_start_date: date
    week_end_date: date
    completed_tasks: int
    completed_blocks: int
    missed_blocks: int
    planned_focus_minutes: int
    completed_focus_minutes: int
    delay_logs: int
    interruption_logs: int
    block_completion_rate: RateMetric


@dataclass(frozen=True)
class FocusTimeSummary:
    """Focus block execution and adherence metrics."""

    planned_focus_minutes: int
    completed_focus_minutes: int
    in_progress_focus_minutes: int
    missed_focus_minutes: int
    planned_blocks_count: int
    completed_blocks_count: int
    missed_blocks_count: int
    focus_execution_rate: RateMetric
    average_completed_focus_block_minutes: OptionalDurationMetric
    longest_completed_focus_block_minutes: OptionalDurationMetric


@dataclass(frozen=True)
class CompletionPatternSummary:
    """Observed behavioral patterns across priorities, days, and local time windows."""

    by_priority: list[PriorityBreakdown] = field(default_factory=list)
    by_time_of_day: list[TimeWindowProductivity] = field(default_factory=list)
    peak_productive_day_of_week: str | None = None
    peak_productive_window: str | None = None
    current_streak_days: int = 0
    longest_streak_days: int = 0


@dataclass(frozen=True)
class RecoveryActivitySummary:
    """Summary of delays, interruptions, missed blocks, and recovery proposals."""

    delay_logs_count: int
    interruption_logs_count: int
    total_delay_minutes_logged: int
    total_interruption_minutes_logged: int
    missed_blocks_count: int
    recovery_proposals_total: int
    recovery_proposals_approved: int
    recovery_proposals_rejected: int
    recovery_proposals_pending: int


@dataclass(frozen=True)
class ProductivityInsight:
    """Deterministic insight backed directly by observed metrics."""

    code: str
    category: str
    severity: str
    title: str
    message: str
    supporting_metric: str | None = None


@dataclass(frozen=True)
class ProductivityRecommendation:
    """Personalized recommendation anchored in the user's actual records."""

    code: str
    priority: str
    title: str
    action: str
    reason: str


@dataclass(frozen=True)
class ProductivityAnalyticsResult:
    """Complete deterministic Productivity Intelligence report."""

    timezone: str
    start_date: date
    end_date: date
    generated_at_utc: datetime
    total_tasks_count: int
    eligible_tasks_count: int
    completed_tasks_count: int
    active_tasks_count: int
    cancelled_tasks_count: int
    task_completion_rate: RateMetric
    block_completion_rate: RateMetric
    planned_vs_actual: PlannedVsActualSummary
    focus_summary: FocusTimeSummary
    delayed_and_overdue_tasks: list[DelayedOrOverdueTaskInfo]
    delayed_tasks_count: int
    overdue_tasks_count: int
    frequently_postponed_tasks: list[PostponedTaskInfo]
    completion_patterns: CompletionPatternSummary
    recovery_summary: RecoveryActivitySummary
    daily_breakdown: list[DailyProductivityPoint]
    weekly_breakdown: list[WeeklyProductivityPoint]
    insights: list[ProductivityInsight]
    recommendations: list[ProductivityRecommendation]
    data_limitations: list[str]


@dataclass(frozen=True)
class ProductivityOverviewResult:
    """Concise dashboard KPI summary derived from the same analytics engine."""

    timezone: str
    start_date: date
    end_date: date
    generated_at_utc: datetime
    completed_tasks_count: int
    eligible_tasks_count: int
    task_completion_rate: RateMetric
    focus_execution_rate: RateMetric
    completed_focus_minutes: int
    planned_vs_actual: PlannedVsActualSummary
    delayed_tasks_count: int
    overdue_tasks_count: int
    frequently_postponed_count: int
    current_streak_days: int
    top_insights: list[ProductivityInsight]
    top_recommendations: list[ProductivityRecommendation]
    data_limitations: list[str]
