"""Pure deterministic Productivity Intelligence calculation engine."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from uuid import UUID
from zoneinfo import ZoneInfo

from app.analytics.types import (
    AnalyticsBlockRecord,
    AnalyticsPreferences,
    AnalyticsProposalRecord,
    AnalyticsTaskLogRecord,
    AnalyticsTaskRecord,
    CompletionPatternSummary,
    DailyProductivityPoint,
    DelayedOrOverdueTaskInfo,
    FocusTimeSummary,
    MetricStatus,
    OptionalDurationMetric,
    PlannedVsActualSummary,
    PostponedTaskInfo,
    PriorityBreakdown,
    ProductivityAnalyticsResult,
    ProductivityInsight,
    ProductivityOverviewResult,
    ProductivityRecommendation,
    RateMetric,
    RecoveryActivitySummary,
    TimeWindowProductivity,
    WeeklyProductivityPoint,
)
from app.core.timezone import validate_iana_timezone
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

_MAX_RANGE_DAYS = 366
_DEFAULT_LOOKBACK_DAYS = 29
_POSTPONEMENT_THRESHOLD = 2

_TIME_WINDOWS: tuple[tuple[str, str], ...] = (
    ("MORNING", "Morning (06:00-12:00)"),
    ("AFTERNOON", "Afternoon (12:00-17:00)"),
    ("EVENING", "Evening (17:00-21:00)"),
    ("NIGHT", "Night (21:00-06:00)"),
)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None or dt.utcoffset() is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _block_minutes(block: AnalyticsBlockRecord) -> int:
    seconds = (_ensure_utc(block.end_time) - _ensure_utc(block.start_time)).total_seconds()
    return max(0, int(seconds // 60))


def _rate_metric(
    numerator: int,
    denominator: int,
    *,
    unavailable_reason: str,
) -> RateMetric:
    if denominator <= 0:
        return RateMetric(
            value=None,
            available=False,
            numerator=0,
            denominator=0,
            unavailable_reason=unavailable_reason,
        )
    return RateMetric(
        value=round((numerator / denominator) * 100.0, 1),
        available=True,
        numerator=numerator,
        denominator=denominator,
        unavailable_reason=None,
    )


def _time_window_key(local_dt: datetime) -> str:
    hour = local_dt.hour
    if 6 <= hour < 12:
        return "MORNING"
    if 12 <= hour < 17:
        return "AFTERNOON"
    if 17 <= hour < 21:
        return "EVENING"
    return "NIGHT"


def resolve_reporting_window(
    tz_name: str,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    reference_now_utc: datetime | None = None,
) -> tuple[str, ZoneInfo, date, date, datetime, datetime, datetime]:
    """Resolve user-timezone reporting date bounds and UTC half-open interval."""
    validated_tz = validate_iana_timezone(tz_name or "UTC")
    tz = ZoneInfo(validated_tz)
    now_utc = _ensure_utc(reference_now_utc or datetime.now(timezone.utc))
    today_local = now_utc.astimezone(tz).date()

    if start_date is None and end_date is None:
        resolved_end = today_local
        resolved_start = resolved_end - timedelta(days=_DEFAULT_LOOKBACK_DAYS)
    elif start_date is not None and end_date is None:
        if start_date > today_local:
            raise ValueError("start_date cannot be in the future when end_date is omitted.")
        resolved_start = start_date
        resolved_end = today_local
    elif start_date is None and end_date is not None:
        resolved_end = end_date
        resolved_start = resolved_end - timedelta(days=_DEFAULT_LOOKBACK_DAYS)
    else:
        assert start_date is not None and end_date is not None
        resolved_start = start_date
        resolved_end = end_date

    if resolved_end < resolved_start:
        raise ValueError("end_date must be on or after start_date.")

    span_days = (resolved_end - resolved_start).days + 1
    if span_days > _MAX_RANGE_DAYS:
        raise ValueError(f"Date range cannot exceed {_MAX_RANGE_DAYS} days.")

    window_start_utc = datetime.combine(resolved_start, time.min, tzinfo=tz).astimezone(
        timezone.utc
    )
    window_end_utc = datetime.combine(
        resolved_end + timedelta(days=1),
        time.min,
        tzinfo=tz,
    ).astimezone(timezone.utc)
    return (
        validated_tz,
        tz,
        resolved_start,
        resolved_end,
        window_start_utc,
        window_end_utc,
        now_utc,
    )


def _compute_streaks(
    daily_points: list[DailyProductivityPoint],
    *,
    today_local: date,
    end_date: date,
) -> tuple[int, int]:
    active_by_date = {
        pt.date: (pt.completed_tasks > 0 or pt.completed_blocks > 0)
        for pt in daily_points
    }

    longest = 0
    running = 0
    for pt in daily_points:
        if active_by_date[pt.date]:
            running += 1
            longest = max(longest, running)
        else:
            running = 0

    anchor = min(end_date, today_local)
    cursor = anchor
    if cursor == today_local and not active_by_date.get(cursor, False):
        cursor = cursor - timedelta(days=1)

    current = 0
    while cursor in active_by_date and active_by_date[cursor]:
        current += 1
        cursor = cursor - timedelta(days=1)

    return current, longest


def compute_productivity_analytics(
    *,
    tasks: list[AnalyticsTaskRecord],
    blocks: list[AnalyticsBlockRecord],
    task_logs: list[AnalyticsTaskLogRecord],
    proposals: list[AnalyticsProposalRecord],
    preferences: AnalyticsPreferences | None = None,
    timezone_override: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    reference_now_utc: datetime | None = None,
) -> ProductivityAnalyticsResult:
    """Compute a complete, strictly deterministic Productivity Intelligence report."""
    prefs = preferences or AnalyticsPreferences()
    requested_tz = timezone_override if timezone_override is not None else prefs.timezone
    (
        tz_name,
        tz,
        resolved_start,
        resolved_end,
        window_start_utc,
        window_end_utc,
        now_utc,
    ) = resolve_reporting_window(
        requested_tz,
        start_date=start_date,
        end_date=end_date,
        reference_now_utc=reference_now_utc,
    )
    today_local = now_utc.astimezone(tz).date()
    includes_present = resolved_start <= today_local <= resolved_end

    data_limitations: list[str] = []

    # Index logs per task
    all_logs_by_task: dict[UUID, list[AnalyticsTaskLogRecord]] = defaultdict(list)
    window_logs: list[AnalyticsTaskLogRecord] = []
    window_logs_by_task: dict[UUID, list[AnalyticsTaskLogRecord]] = defaultdict(list)

    for log in task_logs:
        all_logs_by_task[log.task_id].append(log)
        created_utc = _ensure_utc(log.created_at)
        if window_start_utc <= created_utc < window_end_utc:
            window_logs.append(log)
            window_logs_by_task[log.task_id].append(log)

    # Filter blocks in [window_start_utc, window_end_utc) using start_time
    window_blocks: list[AnalyticsBlockRecord] = []
    blocks_by_task: dict[UUID, list[AnalyticsBlockRecord]] = defaultdict(list)
    for block in blocks:
        start_utc = _ensure_utc(block.start_time)
        if window_start_utc <= start_utc < window_end_utc:
            window_blocks.append(block)
        if block.task_id is not None:
            blocks_by_task[block.task_id].append(block)

    block_task_ids_in_window = {
        b.task_id for b in window_blocks if b.task_id is not None
    }

    # Resolve completion timestamp per completed task (prefer TaskLog COMPLETED)
    completion_ts_by_task: dict[UUID, datetime] = {}
    fallback_completion_ts_count = 0
    for task in tasks:
        if task.status != TaskStatus.COMPLETED:
            continue
        completed_logs = [
            _ensure_utc(l.created_at)
            for l in all_logs_by_task.get(task.id, [])
            if l.action_type == TaskLogAction.COMPLETED
        ]
        if completed_logs:
            completion_ts_by_task[task.id] = max(completed_logs)
        else:
            completion_ts_by_task[task.id] = _ensure_utc(task.updated_at)
            fallback_completion_ts_count += 1

    # Select tasks relevant to the reporting window
    evaluated_tasks: list[AnalyticsTaskRecord] = []
    for task in tasks:
        created_utc = _ensure_utc(task.created_at)
        deadline_utc = _ensure_utc(task.deadline) if task.deadline is not None else None
        in_window = window_start_utc <= created_utc < window_end_utc
        deadline_in_window = (
            deadline_utc is not None
            and window_start_utc <= deadline_utc < window_end_utc
        )
        completed_in_window = (
            task.id in completion_ts_by_task
            and window_start_utc <= completion_ts_by_task[task.id] < window_end_utc
        )
        active_backlog = includes_present and task.status in {
            TaskStatus.TODO,
            TaskStatus.SCHEDULED,
            TaskStatus.IN_PROGRESS,
            TaskStatus.DELAYED,
        }
        has_window_activity = (
            task.id in window_logs_by_task or task.id in block_task_ids_in_window
        )

        if task.status == TaskStatus.COMPLETED:
            if completed_in_window:
                evaluated_tasks.append(task)
        elif in_window or deadline_in_window or active_backlog or has_window_activity:
            evaluated_tasks.append(task)

    completed_tasks = [t for t in evaluated_tasks if t.status == TaskStatus.COMPLETED]
    cancelled_tasks = [t for t in evaluated_tasks if t.status == TaskStatus.CANCELLED]
    eligible_tasks = [t for t in evaluated_tasks if t.status != TaskStatus.CANCELLED]
    active_tasks = [
        t
        for t in evaluated_tasks
        if t.status not in {TaskStatus.COMPLETED, TaskStatus.CANCELLED}
    ]

    if fallback_completion_ts_count > 0 and any(
        t.id in completion_ts_by_task for t in completed_tasks
    ):
        missing_ts_in_eval = sum(
            1
            for t in completed_tasks
            if not any(
                l.action_type == TaskLogAction.COMPLETED
                for l in all_logs_by_task.get(t.id, [])
            )
        )
        if missing_ts_in_eval > 0:
            data_limitations.append(
                f"{missing_ts_in_eval} completed task(s) had no TaskLog COMPLETED entry; "
                "completion timestamps fell back to Task.updated_at."
            )

    task_completion_rate = _rate_metric(
        len(completed_tasks),
        len(eligible_tasks),
        unavailable_reason="No eligible non-cancelled tasks found in the reporting window.",
    )

    # Focus time and block metrics (TASK blocks only for focus tracking)
    task_blocks = [b for b in window_blocks if b.block_type == BlockType.TASK]
    non_cancelled_task_blocks = [
        b for b in task_blocks if b.status != BlockStatus.CANCELLED
    ]
    completed_blocks = [b for b in task_blocks if b.status == BlockStatus.COMPLETED]
    missed_blocks = [b for b in task_blocks if b.status == BlockStatus.MISSED]
    in_progress_blocks = [
        b for b in task_blocks if b.status == BlockStatus.IN_PROGRESS
    ]

    planned_focus_minutes = sum(_block_minutes(b) for b in non_cancelled_task_blocks)
    completed_focus_minutes = sum(_block_minutes(b) for b in completed_blocks)
    in_progress_focus_minutes = sum(_block_minutes(b) for b in in_progress_blocks)
    missed_focus_minutes = sum(_block_minutes(b) for b in missed_blocks)

    block_completion_rate = _rate_metric(
        len(completed_blocks),
        len(non_cancelled_task_blocks),
        unavailable_reason="No non-cancelled task schedule blocks in the reporting window.",
    )
    focus_execution_rate = _rate_metric(
        completed_focus_minutes,
        planned_focus_minutes,
        unavailable_reason="No planned focus minutes scheduled in the reporting window.",
    )

    if completed_blocks:
        durations = [_block_minutes(b) for b in completed_blocks]
        avg_focus_block = OptionalDurationMetric(
            value_minutes=round(sum(durations) / len(durations), 1),
            available=True,
            sample_count=len(durations),
            unavailable_reason=None,
        )
        longest_focus_block = OptionalDurationMetric(
            value_minutes=float(max(durations)),
            available=True,
            sample_count=len(durations),
            unavailable_reason=None,
        )
    else:
        reason = "No completed focus schedule blocks recorded in the reporting window."
        avg_focus_block = OptionalDurationMetric(
            value_minutes=None,
            available=False,
            sample_count=0,
            unavailable_reason=reason,
        )
        longest_focus_block = OptionalDurationMetric(
            value_minutes=None,
            available=False,
            sample_count=0,
            unavailable_reason=reason,
        )

    focus_summary = FocusTimeSummary(
        planned_focus_minutes=planned_focus_minutes,
        completed_focus_minutes=completed_focus_minutes,
        in_progress_focus_minutes=in_progress_focus_minutes,
        missed_focus_minutes=missed_focus_minutes,
        planned_blocks_count=len(non_cancelled_task_blocks),
        completed_blocks_count=len(completed_blocks),
        missed_blocks_count=len(missed_blocks),
        focus_execution_rate=focus_execution_rate,
        average_completed_focus_block_minutes=avg_focus_block,
        longest_completed_focus_block_minutes=longest_focus_block,
    )

    # Planned vs Actual duration using reliable execution TaskLog.logged_minutes on completed tasks
    planned_task_estimated_minutes = sum(
        t.estimated_duration_minutes for t in eligible_tasks
    )
    reliable_planned_sum = 0
    reliable_actual_sum = 0
    reliable_task_count = 0

    for task in completed_tasks:
        exec_logs = [
            l
            for l in all_logs_by_task.get(task.id, [])
            if l.action_type in {TaskLogAction.COMPLETED, TaskLogAction.PAUSED}
            and l.logged_minutes is not None
            and l.logged_minutes >= 0
        ]
        if exec_logs:
            reliable_task_count += 1
            reliable_planned_sum += task.estimated_duration_minutes
            reliable_actual_sum += sum(int(l.logged_minutes or 0) for l in exec_logs)

    if reliable_task_count == 0:
        pva_status = MetricStatus.UNAVAILABLE
        pva_note = (
            "No completed tasks with execution TaskLog logged_minutes (COMPLETED/PAUSED) "
            "were found. Actual task duration tracking is unavailable; completed schedule "
            "block minutes are shown separately under focus metrics."
        )
        data_limitations.append(pva_note)
        planned_vs_actual = PlannedVsActualSummary(
            status=pva_status,
            reliable_task_count=0,
            total_evaluated_tasks=len(completed_tasks),
            planned_task_estimated_minutes=planned_task_estimated_minutes,
            planned_schedule_block_minutes=planned_focus_minutes,
            completed_block_minutes=completed_focus_minutes,
            actual_logged_minutes=None,
            variance_minutes=None,
            estimation_accuracy_percent=None,
            limitation_note=pva_note,
        )
    else:
        if reliable_task_count < len(completed_tasks):
            pva_status = MetricStatus.PARTIAL
            pva_note = (
                f"Actual execution minutes were logged for {reliable_task_count} of "
                f"{len(completed_tasks)} completed task(s); unlogged tasks are excluded "
                "from actual-time totals."
            )
            data_limitations.append(pva_note)
        else:
            pva_status = MetricStatus.AVAILABLE
            pva_note = None

        variance = reliable_actual_sum - reliable_planned_sum
        accuracy: float | None = None
        if reliable_planned_sum > 0:
            accuracy = round(
                max(
                    0.0,
                    100.0
                    - (abs(variance) / reliable_planned_sum) * 100.0,
                ),
                1,
            )

        planned_vs_actual = PlannedVsActualSummary(
            status=pva_status,
            reliable_task_count=reliable_task_count,
            total_evaluated_tasks=len(completed_tasks),
            planned_task_estimated_minutes=planned_task_estimated_minutes,
            planned_schedule_block_minutes=planned_focus_minutes,
            completed_block_minutes=completed_focus_minutes,
            actual_logged_minutes=reliable_actual_sum,
            variance_minutes=variance,
            estimation_accuracy_percent=accuracy,
            limitation_note=pva_note,
        )

    # Delayed & Overdue tasks
    overdue_ref_utc = min(now_utc, window_end_utc)
    delayed_and_overdue_tasks: list[DelayedOrOverdueTaskInfo] = []
    delayed_tasks_count = 0
    overdue_tasks_count = 0

    for task in evaluated_tasks:
        delay_logs = [
            l
            for l in all_logs_by_task.get(task.id, [])
            if l.action_type == TaskLogAction.DELAYED
        ]
        is_delayed = task.status == TaskStatus.DELAYED or len(delay_logs) > 0
        deadline_utc = _ensure_utc(task.deadline) if task.deadline is not None else None
        is_overdue = (
            deadline_utc is not None
            and task.status not in {TaskStatus.COMPLETED, TaskStatus.CANCELLED}
            and deadline_utc < overdue_ref_utc
        )
        if not (is_delayed or is_overdue):
            continue

        if is_delayed:
            delayed_tasks_count += 1
        if is_overdue:
            overdue_tasks_count += 1

        overdue_mins = (
            max(1, int((overdue_ref_utc - deadline_utc).total_seconds() // 60))
            if is_overdue and deadline_utc is not None
            else None
        )
        extra_delayed = sum(
            int(l.logged_minutes)
            for l in delay_logs
            if l.logged_minutes is not None and l.logged_minutes > 0
        )
        delayed_and_overdue_tasks.append(
            DelayedOrOverdueTaskInfo(
                task_id=task.id,
                title=task.title,
                priority=task.priority,
                status=task.status,
                deadline=deadline_utc,
                estimated_duration_minutes=task.estimated_duration_minutes,
                remaining_duration_minutes=task.remaining_duration_minutes,
                is_delayed=is_delayed,
                is_overdue=is_overdue,
                overdue_minutes=overdue_mins,
                delay_logs_count=len(delay_logs),
                extra_delayed_minutes=extra_delayed,
            )
        )

    delayed_and_overdue_tasks.sort(
        key=lambda item: (
            0 if item.is_overdue else 1,
            -(item.overdue_minutes or 0),
            -item.delay_logs_count,
            item.title.lower(),
        )
    )

    # Frequently postponed tasks (missed blocks + delays + interruptions/skips + approved reschedules)
    approved_moves_by_task: dict[UUID, int] = defaultdict(int)
    window_proposals: list[AnalyticsProposalRecord] = []
    for prop in proposals:
        created_utc = _ensure_utc(prop.created_at)
        if window_start_utc <= created_utc < window_end_utc:
            window_proposals.append(prop)
        if prop.status == ProposalStatus.APPROVED:
            for tid, action in prop.task_actions:
                if tid is not None and action in {
                    ProposalActionType.MOVE,
                    ProposalActionType.CANCEL,
                }:
                    approved_moves_by_task[tid] += 1

    frequently_postponed_tasks: list[PostponedTaskInfo] = []
    for task in evaluated_tasks:
        missed_cnt = sum(
            1
            for b in blocks_by_task.get(task.id, [])
            if b.status == BlockStatus.MISSED
        )
        delay_cnt = sum(
            1
            for l in all_logs_by_task.get(task.id, [])
            if l.action_type == TaskLogAction.DELAYED
        )
        interrupted_or_skipped_cnt = sum(
            1
            for l in all_logs_by_task.get(task.id, [])
            if l.action_type
            in {TaskLogAction.INTERRUPTED, TaskLogAction.SKIPPED, TaskLogAction.PAUSED}
        )
        moves_cnt = approved_moves_by_task.get(task.id, 0)
        total_postponements = (
            missed_cnt + delay_cnt + interrupted_or_skipped_cnt + moves_cnt
        )
        if total_postponements >= _POSTPONEMENT_THRESHOLD:
            frequently_postponed_tasks.append(
                PostponedTaskInfo(
                    task_id=task.id,
                    title=task.title,
                    priority=task.priority,
                    status=task.status,
                    missed_blocks_count=missed_cnt,
                    delay_logs_count=delay_cnt,
                    interruption_or_skip_logs_count=interrupted_or_skipped_cnt,
                    rescheduled_moves_count=moves_cnt,
                    total_postponements=total_postponements,
                )
            )

    frequently_postponed_tasks.sort(
        key=lambda item: (-item.total_postponements, item.title.lower())
    )

    # Daily and weekly breakdowns in user timezone
    daily_completed_tasks: dict[date, int] = defaultdict(int)
    daily_completed_blocks: dict[date, int] = defaultdict(int)
    daily_missed_blocks: dict[date, int] = defaultdict(int)
    daily_non_cancelled_blocks: dict[date, int] = defaultdict(int)
    daily_planned_mins: dict[date, int] = defaultdict(int)
    daily_completed_mins: dict[date, int] = defaultdict(int)
    daily_delay_logs: dict[date, int] = defaultdict(int)
    daily_interruption_logs: dict[date, int] = defaultdict(int)

    weekday_scores: dict[str, tuple[int, int]] = defaultdict(lambda: (0, 0))
    window_counts: dict[str, int] = defaultdict(int)
    window_minutes: dict[str, int] = defaultdict(int)

    for task in completed_tasks:
        local_dt = completion_ts_by_task[task.id].astimezone(tz)
        local_day = local_dt.date()
        if resolved_start <= local_day <= resolved_end:
            daily_completed_tasks[local_day] += 1
            day_name = local_dt.strftime("%A")
            prev_mins, prev_cnt = weekday_scores[day_name]
            weekday_scores[day_name] = (prev_mins, prev_cnt + 1)

    for block in task_blocks:
        local_dt = _ensure_utc(block.start_time).astimezone(tz)
        local_day = local_dt.date()
        mins = _block_minutes(block)
        if block.status != BlockStatus.CANCELLED:
            daily_non_cancelled_blocks[local_day] += 1
            daily_planned_mins[local_day] += mins
        if block.status == BlockStatus.COMPLETED:
            daily_completed_blocks[local_day] += 1
            daily_completed_mins[local_day] += mins
            day_name = local_dt.strftime("%A")
            prev_mins, prev_cnt = weekday_scores[day_name]
            weekday_scores[day_name] = (prev_mins + mins, prev_cnt + 1)
            win_key = _time_window_key(local_dt)
            window_counts[win_key] += 1
            window_minutes[win_key] += mins
        elif block.status == BlockStatus.MISSED:
            daily_missed_blocks[local_day] += 1

    # Also credit standalone TaskLog(COMPLETED) time-of-day if no completed blocks exist for that task
    completed_block_task_ids = {
        b.task_id for b in completed_blocks if b.task_id is not None
    }
    for log in window_logs:
        local_dt = _ensure_utc(log.created_at).astimezone(tz)
        local_day = local_dt.date()
        if log.action_type == TaskLogAction.DELAYED:
            daily_delay_logs[local_day] += 1
        elif log.action_type == TaskLogAction.INTERRUPTED:
            daily_interruption_logs[local_day] += 1
        elif (
            log.action_type == TaskLogAction.COMPLETED
            and log.task_id not in completed_block_task_ids
        ):
            win_key = _time_window_key(local_dt)
            window_counts[win_key] += 1

    daily_breakdown: list[DailyProductivityPoint] = []
    total_days = (resolved_end - resolved_start).days + 1
    for offset in range(total_days):
        day = resolved_start + timedelta(days=offset)
        comp_blk = daily_completed_blocks[day]
        total_blk = daily_non_cancelled_blocks[day]
        daily_breakdown.append(
            DailyProductivityPoint(
                date=day,
                completed_tasks=daily_completed_tasks[day],
                completed_blocks=comp_blk,
                missed_blocks=daily_missed_blocks[day],
                planned_focus_minutes=daily_planned_mins[day],
                completed_focus_minutes=daily_completed_mins[day],
                delay_logs=daily_delay_logs[day],
                interruption_logs=daily_interruption_logs[day],
                block_completion_rate=_rate_metric(
                    comp_blk,
                    total_blk,
                    unavailable_reason="No task blocks scheduled on this day.",
                ),
            )
        )

    # Weekly breakdown grouped by ISO year & week
    weekly_buckets: dict[tuple[int, int], list[DailyProductivityPoint]] = defaultdict(list)
    for pt in daily_breakdown:
        iso = pt.date.isocalendar()
        weekly_buckets[(iso.year, iso.week)].append(pt)

    weekly_breakdown: list[WeeklyProductivityPoint] = []
    for (iso_year, iso_week), pts in sorted(weekly_buckets.items()):
        comp_blk = sum(p.completed_blocks for p in pts)
        total_blk = sum(daily_non_cancelled_blocks[p.date] for p in pts)
        weekly_breakdown.append(
            WeeklyProductivityPoint(
                iso_year=iso_year,
                iso_week=iso_week,
                week_start_date=pts[0].date,
                week_end_date=pts[-1].date,
                completed_tasks=sum(p.completed_tasks for p in pts),
                completed_blocks=comp_blk,
                missed_blocks=sum(p.missed_blocks for p in pts),
                planned_focus_minutes=sum(p.planned_focus_minutes for p in pts),
                completed_focus_minutes=sum(p.completed_focus_minutes for p in pts),
                delay_logs=sum(p.delay_logs for p in pts),
                interruption_logs=sum(p.interruption_logs for p in pts),
                block_completion_rate=_rate_metric(
                    comp_blk,
                    total_blk,
                    unavailable_reason="No task blocks scheduled in this week.",
                ),
            )
        )

    # Priority breakdown
    by_priority: list[PriorityBreakdown] = []
    for prio in (
        TaskPriority.CRITICAL,
        TaskPriority.HIGH,
        TaskPriority.MEDIUM,
        TaskPriority.LOW,
    ):
        prio_eligible = [t for t in eligible_tasks if t.priority == prio]
        prio_completed = [t for t in prio_eligible if t.status == TaskStatus.COMPLETED]
        by_priority.append(
            PriorityBreakdown(
                priority=prio,
                total_tasks=len(prio_eligible),
                completed_tasks=len(prio_completed),
                completion_rate=_rate_metric(
                    len(prio_completed),
                    len(prio_eligible),
                    unavailable_reason=f"No {prio.value} priority tasks in window.",
                ),
            )
        )

    by_time_of_day = [
        TimeWindowProductivity(
            window_name=key,
            label=label,
            completed_events=window_counts[key],
            completed_focus_minutes=window_minutes[key],
        )
        for key, label in _TIME_WINDOWS
    ]

    peak_day: str | None = None
    if weekday_scores:
        peak_day = max(
            weekday_scores.items(),
            key=lambda kv: (kv[1][0], kv[1][1], kv[0]),
        )[0]

    peak_window: str | None = None
    active_windows = [w for w in by_time_of_day if w.completed_events > 0]
    if active_windows:
        peak_window = max(
            active_windows,
            key=lambda w: (w.completed_focus_minutes, w.completed_events, w.window_name),
        ).label

    current_streak, longest_streak = _compute_streaks(
        daily_breakdown,
        today_local=today_local,
        end_date=resolved_end,
    )

    completion_patterns = CompletionPatternSummary(
        by_priority=by_priority,
        by_time_of_day=by_time_of_day,
        peak_productive_day_of_week=peak_day,
        peak_productive_window=peak_window,
        current_streak_days=current_streak,
        longest_streak_days=longest_streak,
    )

    # Recovery summary
    delay_logs_in_win = [l for l in window_logs if l.action_type == TaskLogAction.DELAYED]
    interruption_logs_in_win = [
        l for l in window_logs if l.action_type == TaskLogAction.INTERRUPTED
    ]
    recovery_props = [
        p for p in window_proposals if p.proposal_type == ProposalType.RECOVERY
    ]
    recovery_summary = RecoveryActivitySummary(
        delay_logs_count=len(delay_logs_in_win),
        interruption_logs_count=len(interruption_logs_in_win),
        total_delay_minutes_logged=sum(
            int(l.logged_minutes)
            for l in delay_logs_in_win
            if l.logged_minutes is not None and l.logged_minutes > 0
        ),
        total_interruption_minutes_logged=sum(
            int(l.logged_minutes)
            for l in interruption_logs_in_win
            if l.logged_minutes is not None and l.logged_minutes > 0
        ),
        missed_blocks_count=len(missed_blocks),
        recovery_proposals_total=len(recovery_props),
        recovery_proposals_approved=sum(
            1 for p in recovery_props if p.status == ProposalStatus.APPROVED
        ),
        recovery_proposals_rejected=sum(
            1 for p in recovery_props if p.status == ProposalStatus.REJECTED
        ),
        recovery_proposals_pending=sum(
            1 for p in recovery_props if p.status == ProposalStatus.PENDING
        ),
    )

    insights, recommendations = _build_insights_and_recommendations(
        eligible_tasks=eligible_tasks,
        task_completion_rate=task_completion_rate,
        focus_summary=focus_summary,
        planned_vs_actual=planned_vs_actual,
        delayed_and_overdue=delayed_and_overdue_tasks,
        overdue_tasks_count=overdue_tasks_count,
        frequently_postponed=frequently_postponed_tasks,
        completion_patterns=completion_patterns,
        recovery_summary=recovery_summary,
        preferences=prefs,
    )

    return ProductivityAnalyticsResult(
        timezone=tz_name,
        start_date=resolved_start,
        end_date=resolved_end,
        generated_at_utc=now_utc,
        total_tasks_count=len(evaluated_tasks),
        eligible_tasks_count=len(eligible_tasks),
        completed_tasks_count=len(completed_tasks),
        active_tasks_count=len(active_tasks),
        cancelled_tasks_count=len(cancelled_tasks),
        task_completion_rate=task_completion_rate,
        block_completion_rate=block_completion_rate,
        planned_vs_actual=planned_vs_actual,
        focus_summary=focus_summary,
        delayed_and_overdue_tasks=delayed_and_overdue_tasks,
        delayed_tasks_count=delayed_tasks_count,
        overdue_tasks_count=overdue_tasks_count,
        frequently_postponed_tasks=frequently_postponed_tasks,
        completion_patterns=completion_patterns,
        recovery_summary=recovery_summary,
        daily_breakdown=daily_breakdown,
        weekly_breakdown=weekly_breakdown,
        insights=insights,
        recommendations=recommendations,
        data_limitations=data_limitations,
    )


def _build_insights_and_recommendations(
    *,
    eligible_tasks: list[AnalyticsTaskRecord],
    task_completion_rate: RateMetric,
    focus_summary: FocusTimeSummary,
    planned_vs_actual: PlannedVsActualSummary,
    delayed_and_overdue: list[DelayedOrOverdueTaskInfo],
    overdue_tasks_count: int,
    frequently_postponed: list[PostponedTaskInfo],
    completion_patterns: CompletionPatternSummary,
    recovery_summary: RecoveryActivitySummary,
    preferences: AnalyticsPreferences,
) -> tuple[list[ProductivityInsight], list[ProductivityRecommendation]]:
    insights: list[ProductivityInsight] = []
    recommendations: list[ProductivityRecommendation] = []

    if not eligible_tasks and focus_summary.planned_blocks_count == 0:
        insights.append(
            ProductivityInsight(
                code="NO_RECORDED_ACTIVITY",
                category="data_coverage",
                severity="info",
                title="No activity recorded in this reporting window",
                message=(
                    "There are no tasks or schedule blocks in the selected date range "
                    "to compute behavioral insights."
                ),
                supporting_metric="0 tasks, 0 schedule blocks",
            )
        )
        recommendations.append(
            ProductivityRecommendation(
                code="START_TRACKING_TASKS",
                priority="medium",
                title="Create and schedule your initial tasks",
                action="Add tasks via POST /api/v1/tasks and generate a daily schedule proposal.",
                reason="Real task and schedule block history is required to build personalized productivity insights.",
            )
        )
        return insights, recommendations

    # Overdue / delayed task alerts
    if overdue_tasks_count > 0:
        first_overdue = next((t for t in delayed_and_overdue if t.is_overdue), None)
        example = f" (e.g., '{first_overdue.title}')" if first_overdue else ""
        insights.append(
            ProductivityInsight(
                code="OVERDUE_TASKS_PRESENT",
                category="delays",
                severity="warning",
                title="Overdue tasks need attention",
                message=f"{overdue_tasks_count} active task(s) are past their deadline{example}.",
                supporting_metric=f"{overdue_tasks_count} overdue task(s)",
            )
        )
        recommendations.append(
            ProductivityRecommendation(
                code="TRIAGE_OVERDUE_TASKS",
                priority="high",
                title="Triage overdue commitments",
                action=(
                    "Run schedule recovery or adjust lower-priority work in What-If simulation "
                    "before committing a revised plan."
                ),
                reason=f"{overdue_tasks_count} active task(s) have already passed their deadlines.",
            )
        )

    # Frequently postponed tasks
    if frequently_postponed:
        top = frequently_postponed[0]
        insights.append(
            ProductivityInsight(
                code="FREQUENTLY_POSTPONED_TASKS",
                category="postponement",
                severity="warning",
                title="Repeatedly postponed task detected",
                message=(
                    f"'{top.title}' was postponed {top.total_postponements} time(s) "
                    f"across missed blocks, delays, interruptions, or reschedules."
                ),
                supporting_metric=f"{len(frequently_postponed)} frequently postponed task(s)",
            )
        )
        recommendations.append(
            ProductivityRecommendation(
                code="BREAK_DOWN_POSTPONED_WORK",
                priority="high",
                title=f"Break down '{top.title}' into smaller blocks",
                action=(
                    f"Keep splittable=True and consider reducing max_focus_block_minutes "
                    f"(currently {preferences.max_focus_block_minutes}m) or clarifying scope."
                ),
                reason=f"'{top.title}' accumulated {top.total_postponements} postponement event(s).",
            )
        )

    # Planned vs actual variance
    if (
        planned_vs_actual.status != MetricStatus.UNAVAILABLE
        and planned_vs_actual.actual_logged_minutes is not None
        and planned_vs_actual.variance_minutes is not None
    ):
        var = planned_vs_actual.variance_minutes
        if var > 0:
            insights.append(
                ProductivityInsight(
                    code="TIME_UNDERESTIMATION",
                    category="time_estimation",
                    severity="warning" if var > 30 else "info",
                    title="Tasks took longer than estimated",
                    message=(
                        f"Across {planned_vs_actual.reliable_task_count} logged task(s), "
                        f"actual logged work exceeded estimates by {var} minute(s)."
                    ),
                    supporting_metric=(
                        f"{planned_vs_actual.actual_logged_minutes}m actual vs "
                        f"{planned_vs_actual.estimation_accuracy_percent}% accuracy"
                    ),
                )
            )
            recommendations.append(
                ProductivityRecommendation(
                    code="INCREASE_ESTIMATE_BUFFER",
                    priority="medium",
                    title="Add buffer to future duration estimates",
                    action=(
                        f"Increase default_buffer_minutes (currently "
                        f"{preferences.default_buffer_minutes}m) or pad complex task estimates."
                    ),
                    reason=f"Logged execution time ran {var}m over planned estimates.",
                )
            )
        else:
            insights.append(
                ProductivityInsight(
                    code="ACCURATE_OR_AHEAD_ESTIMATES",
                    category="time_estimation",
                    severity="positive",
                    title="Strong time estimation discipline",
                    message=(
                        f"Across {planned_vs_actual.reliable_task_count} logged task(s), "
                        f"actual time stayed within estimates ({planned_vs_actual.estimation_accuracy_percent}% accuracy)."
                    ),
                    supporting_metric=f"{planned_vs_actual.actual_logged_minutes}m actual",
                )
            )
    else:
        recommendations.append(
            ProductivityRecommendation(
                code="LOG_ACTUAL_EXECUTION_MINUTES",
                priority="low",
                title="Record actual execution durations for better forecasts",
                action="Log TaskLog COMPLETED/PAUSED logged_minutes when finishing work blocks.",
                reason="Planned-vs-actual time variance cannot be computed without recorded execution minutes.",
            )
        )

    # Focus execution & missed blocks
    if focus_summary.missed_blocks_count > 0:
        insights.append(
            ProductivityInsight(
                code="MISSED_SCHEDULE_BLOCKS",
                category="focus",
                severity="warning",
                title="Missed focus blocks reduced schedule adherence",
                message=(
                    f"{focus_summary.missed_blocks_count} planned focus block(s) "
                    f"({focus_summary.missed_focus_minutes}m) were missed."
                ),
                supporting_metric=(
                    f"Focus execution rate: {focus_summary.focus_execution_rate.value}%"
                    if focus_summary.focus_execution_rate.value is not None
                    else "0 completed"
                ),
            )
        )
        recommendations.append(
            ProductivityRecommendation(
                code="PROTECT_SCHEDULE_BUFFERS",
                priority="medium",
                title="Leave breathing room between focus sessions",
                action=(
                    f"Consider increasing default_buffer_minutes ({preferences.default_buffer_minutes}m) "
                    "or capping daily_task_limit to prevent cascading misses."
                ),
                reason=f"{focus_summary.missed_blocks_count} focus block(s) were missed in this period.",
            )
        )
    elif (
        focus_summary.focus_execution_rate.available
        and focus_summary.focus_execution_rate.value is not None
        and focus_summary.focus_execution_rate.value >= 80.0
    ):
        insights.append(
            ProductivityInsight(
                code="HIGH_FOCUS_ADHERENCE",
                category="focus",
                severity="positive",
                title="High focus block completion rate",
                message=(
                    f"You completed {focus_summary.completed_focus_minutes} of "
                    f"{focus_summary.planned_focus_minutes} planned focus minutes "
                    f"({focus_summary.focus_execution_rate.value}%)."
                ),
                supporting_metric=f"{focus_summary.completed_blocks_count} completed block(s)",
            )
        )

    # Peak productive window insight
    if completion_patterns.peak_productive_window is not None:
        day_clause = (
            f" and peak day {completion_patterns.peak_productive_day_of_week}"
            if completion_patterns.peak_productive_day_of_week
            else ""
        )
        insights.append(
            ProductivityInsight(
                code="PEAK_PRODUCTIVE_WINDOW",
                category="completion",
                severity="positive",
                title="Peak productivity window identified",
                message=(
                    f"Most completed focus work occurred during "
                    f"{completion_patterns.peak_productive_window}{day_clause}."
                ),
                supporting_metric=f"Current streak: {completion_patterns.current_streak_days} day(s)",
            )
        )
        recommendations.append(
            ProductivityRecommendation(
                code="ALIGN_HIGH_PRIORITY_TO_PEAK",
                priority="low",
                title="Reserve your peak window for HIGH/CRITICAL tasks",
                action=(
                    f"Protect {completion_patterns.peak_productive_window} on your calendar "
                    "for deep, high-priority work."
                ),
                reason="Historical completions show strongest execution in this local time window.",
            )
        )

    # Completion rate summary if few insights yet
    if task_completion_rate.available and task_completion_rate.value is not None:
        if task_completion_rate.value < 50.0 and task_completion_rate.denominator >= 3:
            insights.append(
                ProductivityInsight(
                    code="LOW_TASK_COMPLETION_RATE",
                    category="completion",
                    severity="warning",
                    title="Task completion rate is below 50%",
                    message=(
                        f"{task_completion_rate.numerator} of {task_completion_rate.denominator} "
                        f"eligible tasks were completed ({task_completion_rate.value}%)."
                    ),
                    supporting_metric=f"{task_completion_rate.value}% completion rate",
                )
            )

    if recovery_summary.recovery_proposals_pending > 0:
        recommendations.append(
            ProductivityRecommendation(
                code="REVIEW_PENDING_RECOVERY",
                priority="high",
                title="Review pending recovery proposals",
                action="Inspect pending proposals via GET /api/v1/proposals and approve or reject them.",
                reason=f"{recovery_summary.recovery_proposals_pending} recovery proposal(s) await your decision.",
            )
        )

    return insights, recommendations


def compute_productivity_overview(
    analytics: ProductivityAnalyticsResult,
) -> ProductivityOverviewResult:
    """Derive a concise dashboard overview from a full analytics result."""
    return ProductivityOverviewResult(
        timezone=analytics.timezone,
        start_date=analytics.start_date,
        end_date=analytics.end_date,
        generated_at_utc=analytics.generated_at_utc,
        completed_tasks_count=analytics.completed_tasks_count,
        eligible_tasks_count=analytics.eligible_tasks_count,
        task_completion_rate=analytics.task_completion_rate,
        focus_execution_rate=analytics.focus_summary.focus_execution_rate,
        completed_focus_minutes=analytics.focus_summary.completed_focus_minutes,
        planned_vs_actual=analytics.planned_vs_actual,
        delayed_tasks_count=analytics.delayed_tasks_count,
        overdue_tasks_count=analytics.overdue_tasks_count,
        frequently_postponed_count=len(analytics.frequently_postponed_tasks),
        current_streak_days=analytics.completion_patterns.current_streak_days,
        top_insights=analytics.insights[:3],
        top_recommendations=analytics.recommendations[:3],
        data_limitations=analytics.data_limitations,
    )
