import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  AlertTriangle,
  BarChart3,
  Clock,
  Flame,
  Lightbulb,
  RefreshCw,
  Target,
} from "lucide-react";
import { getProductivityAnalytics } from "../../api/analytics";
import GlassCard from "../../components/common/GlassCard";
import {
  EmptyState,
  ErrorAlert,
  LoadingState,
  PageHeader,
} from "../../components/ui/StateFeedback";
import { PriorityBadge, StatusBadge } from "../../components/ui/StatusBadge";
import { useAuth } from "../../context/AuthContext";
import type { ProductivityAnalyticsResponse } from "../../types/api";
import { formatDateTimeInZone, formatMinutes } from "../../utils/datetime";

export default function AnalyticsPage() {
  const { user } = useAuth();

  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [timezoneInput, setTimezoneInput] = useState(user?.timezone ?? "UTC");
  const [data, setData] = useState<ProductivityAnalyticsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAnalytics = useCallback(
    async (opts?: { start?: string; end?: string; tz?: string }) => {
      setLoading(true);
      setError(null);
      try {
        const resp = await getProductivityAnalytics({
          start_date: (opts?.start ?? startDate) || undefined,
          end_date: (opts?.end ?? endDate) || undefined,
          timezone: (opts?.tz ?? timezoneInput).trim() || undefined,
        });
        setData(resp);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load analytics.");
      } finally {
        setLoading(false);
      }
    },
    // Intentionally omit filter inputs so typing an IANA timezone or date does not
    // fire premature 422 requests before the user clicks Apply Filters.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    []
  );

  useEffect(() => {
    void loadAnalytics();
  }, [loadAnalytics]);

  const handleFilterSubmit = (e: FormEvent) => {
    e.preventDefault();
    void loadAnalytics({ start: startDate, end: endDate, tz: timezoneInput });
  };

  const dailyPoints = data?.daily_breakdown ?? [];
  const visibleDaily = dailyPoints.slice(-14); // Keep chart crisp for latest 14 days in range
  const maxDailyMins = Math.max(
    1,
    ...visibleDaily.map((d) => Math.max(d.planned_focus_minutes, d.completed_focus_minutes))
  );
  const maxWeeklyMins = Math.max(
    1,
    ...(data?.weekly_breakdown ?? []).map((w) =>
      Math.max(w.planned_focus_minutes, w.completed_focus_minutes)
    )
  );

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Productivity Intelligence Engine"
        title="Productivity Analytics"
        description="Deterministic insights across completed tasks, focus blocks, delays, postponement patterns, and honest data-coverage notes."
        actions={
          <button
            type="button"
            onClick={() =>
              void loadAnalytics({
                start: startDate,
                end: endDate,
                tz: timezoneInput,
              })
            }
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-xl border border-white/10 bg-white/5 px-3.5 py-2 text-xs font-semibold text-slate-200 hover:bg-white/10"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
        }
      />

      {/* Filter Bar */}
      <GlassCard className="p-4" hoverGlow={false}>
        <form
          onSubmit={handleFilterSubmit}
          className="grid gap-3 sm:grid-cols-4 sm:items-end"
        >
          <div>
            <label className="mb-1 block text-xs text-slate-400">Start Date</label>
            <input
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              className="w-full rounded-xl border border-white/10 bg-slate-950/70 px-3 py-2 text-xs text-white"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-400">End Date</label>
            <input
              type="date"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
              className="w-full rounded-xl border border-white/10 bg-slate-950/70 px-3 py-2 text-xs text-white"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-400">
              Reporting Timezone (IANA)
            </label>
            <input
              type="text"
              value={timezoneInput}
              onChange={(e) => setTimezoneInput(e.target.value)}
              placeholder="UTC"
              className="w-full rounded-xl border border-white/10 bg-slate-950/70 px-3 py-2 text-xs text-white"
            />
          </div>
          <button
            type="submit"
            disabled={loading}
            className="rounded-xl bg-gradient-to-r from-blue-600 to-purple-600 px-4 py-2 text-xs font-semibold text-white hover:from-blue-500 hover:to-purple-500 disabled:opacity-50"
          >
            Apply Filters
          </button>
        </form>
      </GlassCard>

      {error ? (
        <ErrorAlert
          message={error}
          onRetry={() =>
            void loadAnalytics({
              start: startDate,
              end: endDate,
              tz: timezoneInput,
            })
          }
        />
      ) : null}

      {loading && !data ? (
        <LoadingState message="Computing productivity analytics..." />
      ) : data ? (
        <div className="space-y-6">
          {/* Top KPI Row */}
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <GlassCard className="p-5">
              <div className="flex items-center justify-between text-xs text-slate-400">
                <span>Task Completion Rate</span>
                <Target className="h-4 w-4 text-blue-400" />
              </div>
              <p className="mt-2 text-2xl font-bold text-white">
                {data.task_completion_rate.available &&
                data.task_completion_rate.value !== null
                  ? `${data.task_completion_rate.value}%`
                  : "Unavailable"}
              </p>
              <p className="mt-1 text-xs text-slate-400">
                {data.task_completion_rate.available
                  ? `${data.completed_tasks_count}/${data.eligible_tasks_count} eligible (${data.cancelled_tasks_count} cancelled)`
                  : data.task_completion_rate.unavailable_reason}
              </p>
            </GlassCard>

            <GlassCard className="p-5">
              <div className="flex items-center justify-between text-xs text-slate-400">
                <span>Focus Time Executed</span>
                <Clock className="h-4 w-4 text-purple-400" />
              </div>
              <p className="mt-2 text-2xl font-bold text-white">
                {formatMinutes(data.focus_summary.completed_focus_minutes)}
              </p>
              <p className="mt-1 text-xs text-slate-400">
                {data.focus_summary.focus_execution_rate.available
                  ? `${data.focus_summary.focus_execution_rate.value}% of ${formatMinutes(
                      data.focus_summary.planned_focus_minutes
                    )} planned`
                  : data.focus_summary.focus_execution_rate.unavailable_reason}
              </p>
            </GlassCard>

            <GlassCard className="p-5">
              <div className="flex items-center justify-between text-xs text-slate-400">
                <span>Planned vs. Actual</span>
                <BarChart3 className="h-4 w-4 text-emerald-400" />
              </div>
              <p className="mt-2 text-2xl font-bold text-white">
                {data.planned_vs_actual.status === "UNAVAILABLE"
                  ? "Unavailable"
                  : formatMinutes(data.planned_vs_actual.actual_logged_minutes)}
              </p>
              <p className="mt-1 text-xs text-slate-400">
                Status: {data.planned_vs_actual.status}
                {data.planned_vs_actual.estimation_accuracy_percent !== null
                  ? ` · Accuracy ${data.planned_vs_actual.estimation_accuracy_percent}%`
                  : ""}
              </p>
            </GlassCard>

            <GlassCard className="p-5">
              <div className="flex items-center justify-between text-xs text-slate-400">
                <span>Completion Streak</span>
                <Flame className="h-4 w-4 text-amber-400" />
              </div>
              <p className="mt-2 text-2xl font-bold text-white">
                {data.completion_patterns.current_streak_days}d current
              </p>
              <p className="mt-1 text-xs text-slate-400">
                Longest: {data.completion_patterns.longest_streak_days}d · Peak:{" "}
                {data.completion_patterns.peak_productive_day_of_week ?? "N/A"}
              </p>
            </GlassCard>
          </div>

          {/* Daily & Weekly Focus Charts */}
          <div className="grid gap-6 lg:grid-cols-2">
            {/* Daily Chart */}
            <GlassCard className="p-5" hoverGlow={false}>
              <h2 className="text-base font-semibold text-white">
                Daily Focus Productivity (Last {visibleDaily.length} Days)
              </h2>
              <p className="text-xs text-slate-400">
                Completed vs. planned focus minutes per local day ({data.timezone}).
              </p>

              <div className="mt-4 space-y-2.5">
                {visibleDaily.map((pt) => {
                  const plannedPct = Math.round(
                    (pt.planned_focus_minutes / maxDailyMins) * 100
                  );
                  const completedPct = Math.round(
                    (pt.completed_focus_minutes / maxDailyMins) * 100
                  );
                  return (
                    <div key={pt.date} className="space-y-1 text-xs">
                      <div className="flex justify-between text-slate-300">
                        <span>{pt.date}</span>
                        <span className="text-slate-400">
                          {pt.completed_focus_minutes}m / {pt.planned_focus_minutes}m ·{" "}
                          {pt.completed_tasks} task(s)
                        </span>
                      </div>
                      <div className="relative h-2.5 overflow-hidden rounded-full bg-slate-800">
                        <div
                          style={{ width: `${plannedPct}%` }}
                          className="absolute inset-y-0 left-0 rounded-full bg-slate-600/60"
                        />
                        <div
                          style={{ width: `${completedPct}%` }}
                          className="relative h-full rounded-full bg-gradient-to-r from-blue-500 to-purple-500"
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </GlassCard>

            {/* Weekly Chart */}
            <GlassCard className="p-5" hoverGlow={false}>
              <h2 className="text-base font-semibold text-white">
                Weekly Productivity Rollup ({data.weekly_breakdown.length} Weeks)
              </h2>
              <p className="text-xs text-slate-400">
                ISO-week breakdown of completed focus time, tasks, and missed blocks.
              </p>

              <div className="mt-4 space-y-3">
                {data.weekly_breakdown.map((wk) => {
                  const pct = Math.round(
                    (wk.completed_focus_minutes / maxWeeklyMins) * 100
                  );
                  return (
                    <div
                      key={`${wk.iso_year}-W${wk.iso_week}`}
                      className="rounded-xl border border-white/10 bg-slate-950/50 p-3 text-xs"
                    >
                      <div className="flex justify-between font-medium text-white">
                        <span>
                          {wk.iso_year}-W{String(wk.iso_week).padStart(2, "0")} (
                          {wk.week_start_date} → {wk.week_end_date})
                        </span>
                        <span className="text-blue-300">
                          {formatMinutes(wk.completed_focus_minutes)}
                        </span>
                      </div>
                      <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-800">
                        <div
                          style={{ width: `${pct}%` }}
                          className="h-full rounded-full bg-gradient-to-r from-emerald-500 to-cyan-400"
                        />
                      </div>
                      <p className="mt-1.5 text-[11px] text-slate-400">
                        Tasks completed: {wk.completed_tasks} · Blocks:{" "}
                        {wk.completed_blocks} done / {wk.missed_blocks} missed · Block
                        rate:{" "}
                        {wk.block_completion_rate.available
                          ? `${wk.block_completion_rate.value}%`
                          : "Unavailable"}
                      </p>
                    </div>
                  );
                })}
              </div>
            </GlassCard>
          </div>

          {/* Priority & Time-of-Day Patterns */}
          <div className="grid gap-6 lg:grid-cols-2">
            <GlassCard className="p-5" hoverGlow={false}>
              <h2 className="text-base font-semibold text-white">
                Completion by Priority
              </h2>
              <div className="mt-3 space-y-2.5 text-xs">
                {data.completion_patterns.by_priority.map((row) => (
                  <div
                    key={row.priority}
                    className="flex items-center justify-between rounded-xl border border-white/10 bg-slate-950/50 p-3"
                  >
                    <PriorityBadge priority={row.priority} />
                    <span className="text-slate-300">
                      {row.completed_tasks}/{row.total_tasks} completed
                    </span>
                    <span className="font-semibold text-white">
                      {row.completion_rate.available
                        ? `${row.completion_rate.value}%`
                        : "Unavailable"}
                    </span>
                  </div>
                ))}
              </div>
            </GlassCard>

            <GlassCard className="p-5" hoverGlow={false}>
              <h2 className="text-base font-semibold text-white">
                Time-of-Day Focus Distribution
              </h2>
              <p className="text-xs text-slate-400">
                Peak window:{" "}
                {data.completion_patterns.peak_productive_window ?? "Unavailable"}
              </p>
              <div className="mt-3 space-y-2.5 text-xs">
                {data.completion_patterns.by_time_of_day.map((win) => (
                  <div
                    key={win.window_name}
                    className="flex items-center justify-between rounded-xl border border-white/10 bg-slate-950/50 p-3"
                  >
                    <span className="font-medium text-slate-200">{win.label}</span>
                    <span className="text-slate-400">
                      {win.completed_events} event(s) ·{" "}
                      {formatMinutes(win.completed_focus_minutes)}
                    </span>
                  </div>
                ))}
              </div>
            </GlassCard>
          </div>

          {/* Delayed / Overdue & Frequently Postponed Tasks */}
          <div className="grid gap-6 lg:grid-cols-2">
            <GlassCard className="p-5" hoverGlow={false}>
              <h2 className="flex items-center gap-2 text-base font-semibold text-white">
                <AlertTriangle className="h-4 w-4 text-amber-400" />
                Delayed &amp; Overdue Tasks ({data.delayed_and_overdue_tasks.length})
              </h2>
              {data.delayed_and_overdue_tasks.length === 0 ? (
                <p className="mt-2 text-xs text-slate-400">
                  No delayed or overdue tasks in this window.
                </p>
              ) : (
                <ul className="mt-3 space-y-2 text-xs">
                  {data.delayed_and_overdue_tasks.map((t) => (
                    <li
                      key={t.task_id}
                      className="flex items-center justify-between gap-2 rounded-xl border border-white/10 bg-slate-950/50 p-3"
                    >
                      <div>
                        <p className="font-medium text-white">{t.title}</p>
                        <p className="text-slate-400">
                          {t.is_overdue && t.overdue_minutes
                            ? `Overdue by ${formatMinutes(t.overdue_minutes)}`
                            : "Delayed"}{" "}
                          · Due {formatDateTimeInZone(t.deadline, data.timezone)}
                        </p>
                      </div>
                      <StatusBadge value={t.status} />
                    </li>
                  ))}
                </ul>
              )}
            </GlassCard>

            <GlassCard className="p-5" hoverGlow={false}>
              <h2 className="text-base font-semibold text-white">
                Frequently Postponed Tasks ({data.frequently_postponed_tasks.length})
              </h2>
              {data.frequently_postponed_tasks.length === 0 ? (
                <p className="mt-2 text-xs text-slate-400">
                  No tasks crossed the repeated-postponement threshold (≥ 2 events).
                </p>
              ) : (
                <ul className="mt-3 space-y-2 text-xs">
                  {data.frequently_postponed_tasks.map((p) => (
                    <li
                      key={p.task_id}
                      className="rounded-xl border border-amber-500/25 bg-amber-500/10 p-3"
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-medium text-white">{p.title}</span>
                        <span className="font-semibold text-amber-300">
                          {p.total_postponements} postponements
                        </span>
                      </div>
                      <p className="mt-1 text-[11px] text-amber-200/80">
                        Missed blocks: {p.missed_blocks_count} · Delays:{" "}
                        {p.delay_logs_count} · Interruptions/Skips:{" "}
                        {p.interruption_or_skip_logs_count} · Reschedules:{" "}
                        {p.rescheduled_moves_count}
                      </p>
                    </li>
                  ))}
                </ul>
              )}
            </GlassCard>
          </div>

          {/* Insights & Recommendations */}
          <div className="grid gap-6 lg:grid-cols-2">
            <GlassCard className="p-5" hoverGlow={false}>
              <h2 className="flex items-center gap-2 text-base font-semibold text-white">
                <Lightbulb className="h-4 w-4 text-blue-400" />
                Productivity Insights ({data.insights.length})
              </h2>
              {data.insights.length === 0 ? (
                <EmptyState
                  title="No insights generated"
                  description="Record more task activity to surface deterministic behavioral insights."
                />
              ) : (
                <ul className="mt-3 space-y-2.5 text-xs">
                  {data.insights.map((ins) => (
                    <li
                      key={ins.code}
                      className="rounded-xl border border-white/10 bg-slate-950/50 p-3"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-white">{ins.title}</span>
                        <span className="rounded-full border border-white/10 px-2 py-0.5 text-[10px] uppercase text-slate-400">
                          {ins.severity}
                        </span>
                      </div>
                      <p className="mt-1 text-slate-300">{ins.message}</p>
                      {ins.supporting_metric ? (
                        <p className="mt-1 text-[11px] text-blue-300">
                          {ins.supporting_metric}
                        </p>
                      ) : null}
                    </li>
                  ))}
                </ul>
              )}
            </GlassCard>

            <GlassCard className="p-5" hoverGlow={false}>
              <h2 className="text-base font-semibold text-white">
                Personalized Recommendations ({data.recommendations.length})
              </h2>
              <ul className="mt-3 space-y-2.5 text-xs">
                {data.recommendations.map((rec) => (
                  <li
                    key={rec.code}
                    className="rounded-xl border border-purple-400/20 bg-purple-500/5 p-3"
                  >
                    <p className="font-semibold text-white">{rec.title}</p>
                    <p className="mt-1 text-purple-200">{rec.action}</p>
                    <p className="mt-1 text-[11px] text-slate-400">{rec.reason}</p>
                  </li>
                ))}
              </ul>
            </GlassCard>
          </div>

          {/* Honest Data Limitations */}
          {data.data_limitations.length > 0 ? (
            <div className="rounded-2xl border border-slate-700/60 bg-slate-900/40 p-4 text-xs text-slate-400">
              <p className="font-semibold text-slate-200">
                Data Limitations &amp; Unavailable Telemetry Notes
              </p>
              <ul className="mt-1.5 list-disc space-y-1 pl-4">
                {data.data_limitations.map((lim, idx) => (
                  <li key={idx}>{lim}</li>
                ))}
              </ul>
            </div>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
