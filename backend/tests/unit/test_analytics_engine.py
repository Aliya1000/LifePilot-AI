"""Unit tests for the pure deterministic Productivity Intelligence Engine."""

from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

import pytest

from app.analytics.engine import (
    compute_productivity_analytics,
    compute_productivity_overview,
    resolve_reporting_window,
)
from app.analytics.types import (
    AnalyticsBlockRecord,
    AnalyticsPreferences,
    AnalyticsProposalRecord,
    AnalyticsTaskLogRecord,
    AnalyticsTaskRecord,
    MetricStatus,
)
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


def _now() -> datetime:
    return datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)


def test_empty_user_distinguishes_unavailable_metrics_from_zero() -> None:
    now = _now()
    result = compute_productivity_analytics(
        tasks=[],
        blocks=[],
        task_logs=[],
        proposals=[],
        preferences=AnalyticsPreferences(timezone="UTC"),
        start_date=date(2026, 12, 8),
        end_date=date(2026, 12, 14),
        reference_now_utc=now,
    )

    assert result.total_tasks_count == 0
    assert result.task_completion_rate.available is False
    assert result.task_completion_rate.value is None
    assert result.task_completion_rate.unavailable_reason is not None

    assert result.block_completion_rate.available is False
    assert result.block_completion_rate.value is None

    assert result.focus_summary.focus_execution_rate.available is False
    assert result.focus_summary.focus_execution_rate.value is None
    assert result.focus_summary.average_completed_focus_block_minutes.available is False
    assert result.focus_summary.average_completed_focus_block_minutes.value_minutes is None

    assert result.planned_vs_actual.status == MetricStatus.UNAVAILABLE
    assert result.planned_vs_actual.actual_logged_minutes is None
    assert result.planned_vs_actual.variance_minutes is None
    assert result.planned_vs_actual.estimation_accuracy_percent is None
    assert result.planned_vs_actual.limitation_note is not None

    assert result.completion_patterns.peak_productive_day_of_week is None
    assert result.completion_patterns.peak_productive_window is None
    assert result.completion_patterns.current_streak_days == 0
    assert any(i.code == "NO_RECORDED_ACTIVITY" for i in result.insights)


def test_zero_completion_rate_is_available_when_eligible_tasks_exist() -> None:
    now = _now()
    task_id = uuid4()
    tasks = [
        AnalyticsTaskRecord(
            id=task_id,
            title="Write report",
            priority=TaskPriority.HIGH,
            status=TaskStatus.TODO,
            estimated_duration_minutes=60,
            remaining_duration_minutes=60,
            splittable=True,
            deadline=now + timedelta(days=1),
            created_at=now - timedelta(hours=2),
            updated_at=now - timedelta(hours=2),
        )
    ]
    blocks = [
        AnalyticsBlockRecord(
            id=uuid4(),
            task_id=task_id,
            title="Write report",
            start_time=now - timedelta(hours=2),
            end_time=now - timedelta(hours=1),
            block_type=BlockType.TASK,
            status=BlockStatus.MISSED,
            is_locked=False,
        )
    ]

    result = compute_productivity_analytics(
        tasks=tasks,
        blocks=blocks,
        task_logs=[],
        proposals=[],
        start_date=date(2026, 12, 14),
        end_date=date(2026, 12, 14),
        reference_now_utc=now,
    )

    assert result.task_completion_rate.available is True
    assert result.task_completion_rate.value == 0.0
    assert result.task_completion_rate.numerator == 0
    assert result.task_completion_rate.denominator == 1

    assert result.block_completion_rate.available is True
    assert result.block_completion_rate.value == 0.0
    assert result.focus_summary.missed_blocks_count == 1


def test_planned_vs_actual_distinguishes_partial_and_full_actual_logs() -> None:
    now = _now()
    t1 = uuid4()
    t2 = uuid4()
    t_in_progress = uuid4()

    tasks = [
        AnalyticsTaskRecord(
            id=t1,
            title="API Design",
            priority=TaskPriority.HIGH,
            status=TaskStatus.COMPLETED,
            estimated_duration_minutes=60,
            remaining_duration_minutes=0,
            splittable=True,
            deadline=None,
            created_at=now - timedelta(hours=5),
            updated_at=now - timedelta(hours=1),
        ),
        AnalyticsTaskRecord(
            id=t2,
            title="Database Cleanup",
            priority=TaskPriority.MEDIUM,
            status=TaskStatus.COMPLETED,
            estimated_duration_minutes=45,
            remaining_duration_minutes=0,
            splittable=True,
            deadline=None,
            created_at=now - timedelta(hours=4),
            updated_at=now - timedelta(hours=1),
        ),
        AnalyticsTaskRecord(
            id=t_in_progress,
            title="Ongoing Migration",
            priority=TaskPriority.LOW,
            status=TaskStatus.IN_PROGRESS,
            estimated_duration_minutes=120,
            remaining_duration_minutes=90,
            splittable=True,
            deadline=None,
            created_at=now - timedelta(hours=3),
            updated_at=now - timedelta(hours=1),
        ),
    ]

    logs = [
        AnalyticsTaskLogRecord(
            id=uuid4(),
            task_id=t1,
            action_type=TaskLogAction.COMPLETED,
            logged_minutes=75,
            details="Finished API design",
            created_at=now - timedelta(hours=1),
        ),
        # Partial PAUSED log on an incomplete task must not skew completed variance
        AnalyticsTaskLogRecord(
            id=uuid4(),
            task_id=t_in_progress,
            action_type=TaskLogAction.PAUSED,
            logged_minutes=30,
            details="Paused midway",
            created_at=now - timedelta(hours=1),
        ),
    ]

    partial_res = compute_productivity_analytics(
        tasks=tasks,
        blocks=[],
        task_logs=logs,
        proposals=[],
        start_date=date(2026, 12, 14),
        end_date=date(2026, 12, 14),
        reference_now_utc=now,
    )

    assert partial_res.planned_vs_actual.status == MetricStatus.PARTIAL
    assert partial_res.planned_vs_actual.reliable_task_count == 1
    assert partial_res.planned_vs_actual.actual_logged_minutes == 75
    assert partial_res.planned_vs_actual.variance_minutes == 15
    assert partial_res.planned_vs_actual.estimation_accuracy_percent == 75.0
    assert partial_res.planned_vs_actual.limitation_note is not None
    assert any(i.code == "TIME_UNDERESTIMATION" for i in partial_res.insights)

    # Adding completion log with minutes for t2 turns coverage into AVAILABLE
    logs.append(
        AnalyticsTaskLogRecord(
            id=uuid4(),
            task_id=t2,
            action_type=TaskLogAction.COMPLETED,
            logged_minutes=45,
            details="Done",
            created_at=now - timedelta(minutes=30),
        )
    )
    full_res = compute_productivity_analytics(
        tasks=tasks,
        blocks=[],
        task_logs=logs,
        proposals=[],
        start_date=date(2026, 12, 14),
        end_date=date(2026, 12, 14),
        reference_now_utc=now,
    )
    assert full_res.planned_vs_actual.status == MetricStatus.AVAILABLE
    assert full_res.planned_vs_actual.reliable_task_count == 2
    assert full_res.planned_vs_actual.actual_logged_minutes == 120
    assert full_res.planned_vs_actual.variance_minutes == 15


def test_delayed_overdue_and_frequently_postponed_detection() -> None:
    now = _now()
    postponed_id = uuid4()
    overdue_id = uuid4()
    single_delay_id = uuid4()

    tasks = [
        AnalyticsTaskRecord(
            id=postponed_id,
            title="Refactor Auth",
            priority=TaskPriority.CRITICAL,
            status=TaskStatus.DELAYED,
            estimated_duration_minutes=90,
            remaining_duration_minutes=90,
            splittable=False,
            deadline=now - timedelta(minutes=90),
            created_at=now - timedelta(days=2),
            updated_at=now - timedelta(hours=1),
        ),
        AnalyticsTaskRecord(
            id=overdue_id,
            title="Submit Form",
            priority=TaskPriority.HIGH,
            status=TaskStatus.TODO,
            estimated_duration_minutes=30,
            remaining_duration_minutes=30,
            splittable=True,
            deadline=now - timedelta(minutes=45),
            created_at=now - timedelta(days=1),
            updated_at=now - timedelta(hours=2),
        ),
        AnalyticsTaskRecord(
            id=single_delay_id,
            title="Minor Note",
            priority=TaskPriority.LOW,
            status=TaskStatus.TODO,
            estimated_duration_minutes=20,
            remaining_duration_minutes=20,
            splittable=True,
            deadline=now + timedelta(days=2),
            created_at=now - timedelta(hours=6),
            updated_at=now - timedelta(hours=6),
        ),
    ]

    blocks = [
        AnalyticsBlockRecord(
            id=uuid4(),
            task_id=postponed_id,
            title="Refactor Auth",
            start_time=now - timedelta(hours=5),
            end_time=now - timedelta(hours=4),
            block_type=BlockType.TASK,
            status=BlockStatus.MISSED,
            is_locked=False,
        )
    ]
    logs = [
        AnalyticsTaskLogRecord(
            id=uuid4(),
            task_id=postponed_id,
            action_type=TaskLogAction.DELAYED,
            logged_minutes=30,
            details="Blocked by dependency",
            created_at=now - timedelta(hours=3),
        ),
        AnalyticsTaskLogRecord(
            id=uuid4(),
            task_id=single_delay_id,
            action_type=TaskLogAction.INTERRUPTED,
            logged_minutes=15,
            details="Quick call",
            created_at=now - timedelta(hours=2),
        ),
    ]
    proposals = [
        AnalyticsProposalRecord(
            id=uuid4(),
            proposal_type=ProposalType.RECOVERY,
            status=ProposalStatus.APPROVED,
            created_at=now - timedelta(hours=3),
            decision_at=now - timedelta(hours=2, minutes=50),
            task_actions=((postponed_id, ProposalActionType.MOVE),),
        ),
        # Rejected proposals must not inflate postponement count
        AnalyticsProposalRecord(
            id=uuid4(),
            proposal_type=ProposalType.RECOVERY,
            status=ProposalStatus.REJECTED,
            created_at=now - timedelta(hours=2),
            decision_at=now - timedelta(hours=1, minutes=50),
            task_actions=((single_delay_id, ProposalActionType.MOVE),),
        ),
    ]

    result = compute_productivity_analytics(
        tasks=tasks,
        blocks=blocks,
        task_logs=logs,
        proposals=proposals,
        start_date=date(2026, 12, 12),
        end_date=date(2026, 12, 14),
        reference_now_utc=now,
    )

    assert result.overdue_tasks_count == 2
    assert result.delayed_tasks_count == 1
    assert len(result.frequently_postponed_tasks) == 1
    top_postponed = result.frequently_postponed_tasks[0]
    assert top_postponed.task_id == postponed_id
    assert top_postponed.missed_blocks_count == 1
    assert top_postponed.delay_logs_count == 1
    assert top_postponed.rescheduled_moves_count == 1
    assert top_postponed.total_postponements == 3
    assert result.recovery_summary.recovery_proposals_approved == 1
    assert result.recovery_summary.recovery_proposals_rejected == 1


def test_timezone_rollups_patterns_streaks_and_range_validation() -> None:
    # 2026-12-13T20:00:00Z is 2026-12-14 01:30+05:30 in Asia/Kolkata
    now = datetime(2026, 12, 14, 15, 0, tzinfo=timezone.utc)
    t_day1 = uuid4()
    t_day2 = uuid4()

    tasks = [
        AnalyticsTaskRecord(
            id=t_day1,
            title="Study Algorithms",
            priority=TaskPriority.HIGH,
            status=TaskStatus.COMPLETED,
            estimated_duration_minutes=60,
            remaining_duration_minutes=0,
            splittable=True,
            deadline=None,
            created_at=datetime(2026, 12, 12, 4, 0, tzinfo=timezone.utc),
            updated_at=datetime(2026, 12, 13, 6, 0, tzinfo=timezone.utc),
        ),
        AnalyticsTaskRecord(
            id=t_day2,
            title="Early Morning Study",
            priority=TaskPriority.MEDIUM,
            status=TaskStatus.COMPLETED,
            estimated_duration_minutes=90,
            remaining_duration_minutes=0,
            splittable=True,
            deadline=None,
            created_at=datetime(2026, 12, 13, 20, 0, tzinfo=timezone.utc),
            updated_at=datetime(2026, 12, 14, 3, 0, tzinfo=timezone.utc),
        ),
    ]
    blocks = [
        # 2026-12-13 10:00-11:00 IST (04:30-05:30 UTC)
        AnalyticsBlockRecord(
            id=uuid4(),
            task_id=t_day1,
            title="Study Algorithms",
            start_time=datetime(2026, 12, 13, 4, 30, tzinfo=timezone.utc),
            end_time=datetime(2026, 12, 13, 5, 30, tzinfo=timezone.utc),
            block_type=BlockType.TASK,
            status=BlockStatus.COMPLETED,
            is_locked=False,
        ),
        # 2026-12-14 08:00-09:30 IST (02:30-04:00 UTC)
        AnalyticsBlockRecord(
            id=uuid4(),
            task_id=t_day2,
            title="Early Morning Study",
            start_time=datetime(2026, 12, 14, 2, 30, tzinfo=timezone.utc),
            end_time=datetime(2026, 12, 14, 4, 0, tzinfo=timezone.utc),
            block_type=BlockType.TASK,
            status=BlockStatus.COMPLETED,
            is_locked=False,
        ),
    ]
    logs = [
        AnalyticsTaskLogRecord(
            id=uuid4(),
            task_id=t_day1,
            action_type=TaskLogAction.COMPLETED,
            logged_minutes=60,
            details=None,
            created_at=datetime(2026, 12, 13, 5, 30, tzinfo=timezone.utc),
        ),
        AnalyticsTaskLogRecord(
            id=uuid4(),
            task_id=t_day2,
            action_type=TaskLogAction.COMPLETED,
            logged_minutes=90,
            details=None,
            created_at=datetime(2026, 12, 14, 4, 0, tzinfo=timezone.utc),
        ),
    ]

    result = compute_productivity_analytics(
        tasks=tasks,
        blocks=blocks,
        task_logs=logs,
        proposals=[],
        preferences=AnalyticsPreferences(timezone="Asia/Kolkata"),
        start_date=date(2026, 12, 12),
        end_date=date(2026, 12, 14),
        reference_now_utc=now,
    )

    assert result.timezone == "Asia/Kolkata"
    assert len(result.daily_breakdown) == 3
    by_day = {pt.date: pt for pt in result.daily_breakdown}
    assert by_day[date(2026, 12, 13)].completed_focus_minutes == 60
    assert by_day[date(2026, 12, 14)].completed_focus_minutes == 90
    assert len(result.weekly_breakdown) == 2  # Sun Dec 13 (W50) & Mon Dec 14 (W51)
    assert result.completion_patterns.current_streak_days == 2
    assert result.completion_patterns.longest_streak_days == 2
    assert result.completion_patterns.peak_productive_window == "Morning (06:00-12:00)"
    assert result.completion_patterns.peak_productive_day_of_week == "Monday"

    overview = compute_productivity_overview(result)
    assert overview.completed_focus_minutes == 150
    assert overview.current_streak_days == 2

    with pytest.raises(ValueError, match="end_date must be on or after start_date"):
        resolve_reporting_window(
            "UTC",
            start_date=date(2026, 12, 14),
            end_date=date(2026, 12, 10),
        )

    with pytest.raises(ValueError, match="Unsupported IANA timezone"):
        resolve_reporting_window("Invalid/Zone")
