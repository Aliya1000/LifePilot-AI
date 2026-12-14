"""Pydantic v2 response schemas for the Productivity Intelligence Engine."""

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.analytics.types import MetricStatus
from app.models.enums import TaskPriority, TaskStatus


class RateMetricResponse(BaseModel):
    """Percentage rate paired with availability and exact counts."""

    model_config = ConfigDict(from_attributes=True)

    value: float | None = None
    available: bool
    numerator: int
    denominator: int
    unavailable_reason: str | None = None


class OptionalDurationMetricResponse(BaseModel):
    """Duration metric paired with availability and sample count."""

    model_config = ConfigDict(from_attributes=True)

    value_minutes: float | None = None
    available: bool
    sample_count: int
    unavailable_reason: str | None = None


class PlannedVsActualResponse(BaseModel):
    """Comparison of planned task estimates against reliably logged actual execution."""

    model_config = ConfigDict(from_attributes=True)

    status: MetricStatus
    reliable_task_count: int
    total_evaluated_tasks: int
    planned_task_estimated_minutes: int
    planned_schedule_block_minutes: int
    completed_block_minutes: int
    actual_logged_minutes: int | None = None
    variance_minutes: int | None = None
    estimation_accuracy_percent: float | None = None
    limitation_note: str | None = None


class DelayedOrOverdueTaskResponse(BaseModel):
    """Delayed or overdue task detail derived from database records."""

    model_config = ConfigDict(from_attributes=True)

    task_id: UUID
    title: str
    priority: TaskPriority
    status: TaskStatus
    deadline: datetime | None = None
    estimated_duration_minutes: int
    remaining_duration_minutes: int
    is_delayed: bool
    is_overdue: bool
    overdue_minutes: int | None = None
    delay_logs_count: int
    extra_delayed_minutes: int


class PostponedTaskResponse(BaseModel):
    """Task showing repeated postponements across missed blocks, logs, and reschedules."""

    model_config = ConfigDict(from_attributes=True)

    task_id: UUID
    title: str
    priority: TaskPriority
    status: TaskStatus
    missed_blocks_count: int
    delay_logs_count: int
    interruption_or_skip_logs_count: int
    rescheduled_moves_count: int
    total_postponements: int


class PriorityBreakdownResponse(BaseModel):
    """Task completion metrics grouped by priority."""

    model_config = ConfigDict(from_attributes=True)

    priority: TaskPriority
    total_tasks: int
    completed_tasks: int
    completion_rate: RateMetricResponse


class TimeWindowProductivityResponse(BaseModel):
    """Completed work grouped by local time-of-day window."""

    model_config = ConfigDict(from_attributes=True)

    window_name: str
    label: str
    completed_events: int
    completed_focus_minutes: int


class DailyProductivityPointResponse(BaseModel):
    """Per-day productivity rollup in the user's local timezone."""

    model_config = ConfigDict(from_attributes=True)

    date: date
    completed_tasks: int
    completed_blocks: int
    missed_blocks: int
    planned_focus_minutes: int
    completed_focus_minutes: int
    delay_logs: int
    interruption_logs: int
    block_completion_rate: RateMetricResponse


class WeeklyProductivityPointResponse(BaseModel):
    """Per-ISO-week productivity rollup in the user's local timezone."""

    model_config = ConfigDict(from_attributes=True)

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
    block_completion_rate: RateMetricResponse


class FocusTimeSummaryResponse(BaseModel):
    """Focus schedule block execution metrics."""

    model_config = ConfigDict(from_attributes=True)

    planned_focus_minutes: int
    completed_focus_minutes: int
    in_progress_focus_minutes: int
    missed_focus_minutes: int
    planned_blocks_count: int
    completed_blocks_count: int
    missed_blocks_count: int
    focus_execution_rate: RateMetricResponse
    average_completed_focus_block_minutes: OptionalDurationMetricResponse
    longest_completed_focus_block_minutes: OptionalDurationMetricResponse


class CompletionPatternSummaryResponse(BaseModel):
    """Observed behavioral patterns across priorities, local windows, and streaks."""

    model_config = ConfigDict(from_attributes=True)

    by_priority: list[PriorityBreakdownResponse] = Field(default_factory=list)
    by_time_of_day: list[TimeWindowProductivityResponse] = Field(default_factory=list)
    peak_productive_day_of_week: str | None = None
    peak_productive_window: str | None = None
    current_streak_days: int
    longest_streak_days: int


class RecoveryActivitySummaryResponse(BaseModel):
    """Summary of delays, interruptions, missed blocks, and recovery proposals."""

    model_config = ConfigDict(from_attributes=True)

    delay_logs_count: int
    interruption_logs_count: int
    total_delay_minutes_logged: int
    total_interruption_minutes_logged: int
    missed_blocks_count: int
    recovery_proposals_total: int
    recovery_proposals_approved: int
    recovery_proposals_rejected: int
    recovery_proposals_pending: int


class ProductivityInsightResponse(BaseModel):
    """Deterministic productivity insight grounded in observed metrics."""

    model_config = ConfigDict(from_attributes=True)

    code: str
    category: str
    severity: str
    title: str
    message: str
    supporting_metric: str | None = None


class ProductivityRecommendationResponse(BaseModel):
    """Personalized recommendation backed by actual user activity."""

    model_config = ConfigDict(from_attributes=True)

    code: str
    priority: str
    title: str
    action: str
    reason: str


class ProductivityAnalyticsResponse(BaseModel):
    """Full Productivity Intelligence report returned by GET /api/v1/analytics/productivity."""

    model_config = ConfigDict(from_attributes=True)

    timezone: str
    start_date: date
    end_date: date
    generated_at_utc: datetime
    total_tasks_count: int
    eligible_tasks_count: int
    completed_tasks_count: int
    active_tasks_count: int
    cancelled_tasks_count: int
    task_completion_rate: RateMetricResponse
    block_completion_rate: RateMetricResponse
    planned_vs_actual: PlannedVsActualResponse
    focus_summary: FocusTimeSummaryResponse
    delayed_and_overdue_tasks: list[DelayedOrOverdueTaskResponse] = Field(
        default_factory=list
    )
    delayed_tasks_count: int
    overdue_tasks_count: int
    frequently_postponed_tasks: list[PostponedTaskResponse] = Field(
        default_factory=list
    )
    completion_patterns: CompletionPatternSummaryResponse
    recovery_summary: RecoveryActivitySummaryResponse
    daily_breakdown: list[DailyProductivityPointResponse] = Field(default_factory=list)
    weekly_breakdown: list[WeeklyProductivityPointResponse] = Field(default_factory=list)
    insights: list[ProductivityInsightResponse] = Field(default_factory=list)
    recommendations: list[ProductivityRecommendationResponse] = Field(
        default_factory=list
    )
    data_limitations: list[str] = Field(default_factory=list)


class ProductivityOverviewResponse(BaseModel):
    """Concise dashboard KPI summary returned by GET /api/v1/analytics/overview."""

    model_config = ConfigDict(from_attributes=True)

    timezone: str
    start_date: date
    end_date: date
    generated_at_utc: datetime
    completed_tasks_count: int
    eligible_tasks_count: int
    task_completion_rate: RateMetricResponse
    focus_execution_rate: RateMetricResponse
    completed_focus_minutes: int
    planned_vs_actual: PlannedVsActualResponse
    delayed_tasks_count: int
    overdue_tasks_count: int
    frequently_postponed_count: int
    current_streak_days: int
    top_insights: list[ProductivityInsightResponse] = Field(default_factory=list)
    top_recommendations: list[ProductivityRecommendationResponse] = Field(
        default_factory=list
    )
    data_limitations: list[str] = Field(default_factory=list)
