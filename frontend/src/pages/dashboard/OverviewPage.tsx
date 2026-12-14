import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import {
  AlertTriangle,
  CalendarClock,
  CheckCircle2,
  Clock,
  Flame,
  RefreshCw,
  Sparkles,
  Target,
} from "lucide-react";
import { getProductivityOverview } from "../../api/analytics";
import { listScheduleBlocks } from "../../api/schedule";
import { listTasks } from "../../api/tasks";
import GlassCard from "../../components/common/GlassCard";
import {
  EmptyState,
  ErrorAlert,
  LoadingState,
  PageHeader,
} from "../../components/ui/StateFeedback";
import { PriorityBadge, StatusBadge } from "../../components/ui/StatusBadge";
import { useAuth } from "../../context/AuthContext";
import type {
  ProductivityOverviewResponse,
  ScheduleBlockResponse,
  TaskResponse,
} from "../../types/api";
import {
  durationBetweenMinutes,
  formatDateTimeInZone,
  formatMinutes,
  formatTimeInZone,
  getLocalDateKey,
  getTodayDateKey,
} from "../../utils/datetime";

export default function OverviewPage() {
  const { user } = useAuth();
  const tz = user?.timezone ?? "UTC";

  const [overview, setOverview] = useState<ProductivityOverviewResponse | null>(null);
  const [blocks, setBlocks] = useState<ScheduleBlockResponse[]>([]);
  const [tasks, setTasks] = useState<TaskResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [ov, blk, tsk] = await Promise.all([
        getProductivityOverview(),
        listScheduleBlocks(),
        listTasks({ limit: 100 }),
      ]);
      setOverview(ov);
      setBlocks(blk);
      setTasks(tsk.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dashboard overview.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const todayKey = getTodayDateKey(tz);
  const todaysBlocks = blocks
    .filter((b) => getLocalDateKey(b.start_time, tz) === todayKey)
    .sort((a, b) => new Date(a.start_time).getTime() - new Date(b.start_time).getTime());

  const activeTodayBlocks = todaysBlocks.filter((b) => b.status !== "CANCELLED");
  const completedTodayBlocks = todaysBlocks.filter((b) => b.status === "COMPLETED");
  const todayBlockPct =
    activeTodayBlocks.length > 0
      ? Math.round((completedTodayBlocks.length / activeTodayBlocks.length) * 100)
      : null;

  const pendingTasks = tasks.filter(
    (t) => t.status !== "COMPLETED" && t.status !== "CANCELLED"
  );
  const completedTasks = tasks.filter((t) => t.status === "COMPLETED");
  const upcomingDeadlines = pendingTasks
    .filter((t) => Boolean(t.deadline))
    .sort(
      (a, b) =>
        new Date(a.deadline as string).getTime() -
        new Date(b.deadline as string).getTime()
    )
    .slice(0, 6);

  return (
    <div>
      <PageHeader
        eyebrow="Command Center"
        title={`Welcome back, ${user?.name ?? "Pilot"}`}
        description="Real-time view of today's schedule, pending commitments, deadlines, and deterministic productivity metrics."
        actions={
          <>
            <button
              type="button"
              onClick={() => void loadData()}
              disabled={loading}
              className="inline-flex items-center gap-2 rounded-xl border border-white/10 bg-white/5 px-3.5 py-2 text-xs font-semibold text-slate-200 transition hover:bg-white/10 disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              Refresh
            </button>
            <Link
              to="/app/tasks"
              className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 to-purple-600 px-4 py-2 text-xs font-semibold text-white shadow-[0_0_20px_rgba(59,130,246,0.3)] hover:from-blue-500 hover:to-purple-500"
            >
              <Sparkles className="h-3.5 w-3.5" />
              New Task / AI Extract
            </Link>
          </>
        }
      />

      {error ? (
        <div className="mb-6">
          <ErrorAlert message={error} onRetry={() => void loadData()} />
        </div>
      ) : null}

      {loading && !overview ? (
        <LoadingState message="Loading your workspace overview..." />
      ) : (
        <div className="space-y-6">
          {/* KPI Strip */}
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <GlassCard className="p-5">
              <div className="flex items-center justify-between text-xs text-slate-400">
                <span>Task Completion Rate</span>
                <Target className="h-4 w-4 text-blue-400" />
              </div>
              <p className="mt-2 text-2xl font-bold text-white">
                {overview?.task_completion_rate.available &&
                overview.task_completion_rate.value !== null
                  ? `${overview.task_completion_rate.value}%`
                  : "Unavailable"}
              </p>
              <p className="mt-1 text-xs text-slate-400">
                {overview?.task_completion_rate.available
                  ? `${overview.completed_tasks_count} of ${overview.eligible_tasks_count} eligible tasks`
                  : overview?.task_completion_rate.unavailable_reason ??
                    "No eligible tasks recorded yet."}
              </p>
            </GlassCard>

            <GlassCard className="p-5">
              <div className="flex items-center justify-between text-xs text-slate-400">
                <span>Focus Time Completed</span>
                <Clock className="h-4 w-4 text-purple-400" />
              </div>
              <p className="mt-2 text-2xl font-bold text-white">
                {formatMinutes(overview?.completed_focus_minutes ?? 0)}
              </p>
              <p className="mt-1 text-xs text-slate-400">
                {overview?.focus_execution_rate.available &&
                overview.focus_execution_rate.value !== null
                  ? `${overview.focus_execution_rate.value}% of planned focus blocks`
                  : overview?.focus_execution_rate.unavailable_reason ??
                    "No planned focus blocks yet."}
              </p>
            </GlassCard>

            <GlassCard className="p-5">
              <div className="flex items-center justify-between text-xs text-slate-400">
                <span>Delayed & Overdue</span>
                <AlertTriangle className="h-4 w-4 text-amber-400" />
              </div>
              <p className="mt-2 text-2xl font-bold text-white">
                {(overview?.overdue_tasks_count ?? 0) +
                  (overview?.delayed_tasks_count ?? 0)}
              </p>
              <p className="mt-1 text-xs text-slate-400">
                {overview?.overdue_tasks_count ?? 0} overdue ·{" "}
                {overview?.delayed_tasks_count ?? 0} delayed
              </p>
            </GlassCard>

            <GlassCard className="p-5">
              <div className="flex items-center justify-between text-xs text-slate-400">
                <span>Productivity Streak</span>
                <Flame className="h-4 w-4 text-emerald-400" />
              </div>
              <p className="mt-2 text-2xl font-bold text-white">
                {overview?.current_streak_days ?? 0} day
                {(overview?.current_streak_days ?? 0) === 1 ? "" : "s"}
              </p>
              <p className="mt-1 text-xs text-slate-400">
                Actual duration status:{" "}
                <span className="font-semibold text-slate-200">
                  {overview?.planned_vs_actual.status ?? "UNAVAILABLE"}
                </span>
              </p>
            </GlassCard>
          </div>

          {/* Daily Progress Visualization */}
          <GlassCard className="p-5" hoverGlow={false}>
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h2 className="text-base font-semibold text-white">
                  Daily Progress Visualization ({todayKey})
                </h2>
                <p className="text-xs text-slate-400">
                  Tracks today&apos;s completed schedule blocks and active backlog ratio
                  in {tz}.
                </p>
              </div>
              <span className="text-xs font-semibold text-blue-300">
                {todayBlockPct !== null
                  ? `${completedTodayBlocks.length}/${activeTodayBlocks.length} blocks (${todayBlockPct}%)`
                  : "No blocks scheduled today"}
              </span>
            </div>

            <div className="mt-4 space-y-3">
              <div>
                <div className="mb-1 flex justify-between text-xs text-slate-300">
                  <span>Today&apos;s Scheduled Block Execution</span>
                  <span>{todayBlockPct !== null ? `${todayBlockPct}%` : "N/A"}</span>
                </div>
                <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-800">
                  <motion.div
                    initial={{ width: 0 }}
                    animate={{ width: `${todayBlockPct ?? 0}%` }}
                    transition={{ duration: 0.6 }}
                    className="h-full rounded-full bg-gradient-to-r from-blue-500 to-purple-500"
                  />
                </div>
              </div>

              <div>
                <div className="mb-1 flex justify-between text-xs text-slate-300">
                  <span>Overall Task Completion (Window)</span>
                  <span>
                    {overview?.task_completion_rate.available &&
                    overview.task_completion_rate.value !== null
                      ? `${overview.task_completion_rate.value}%`
                      : "Unavailable"}
                  </span>
                </div>
                <div className="h-2.5 w-full overflow-hidden rounded-full bg-slate-800">
                  <motion.div
                    initial={{ width: 0 }}
                    animate={{
                      width: `${
                        overview?.task_completion_rate.available &&
                        overview.task_completion_rate.value !== null
                          ? overview.task_completion_rate.value
                          : 0
                      }%`,
                    }}
                    transition={{ duration: 0.6 }}
                    className="h-full rounded-full bg-gradient-to-r from-emerald-500 to-teal-400"
                  />
                </div>
              </div>
            </div>
          </GlassCard>

          {/* Main Grid: Today's Schedule + Deadlines & Pending/Completed Tasks */}
          <div className="grid gap-6 lg:grid-cols-12">
            {/* Today's Schedule */}
            <div className="space-y-4 lg:col-span-7">
              <div className="flex items-center justify-between">
                <h2 className="text-lg font-semibold text-white">
                  Today&apos;s Schedule
                </h2>
                <Link
                  to="/app/schedule"
                  className="text-xs font-medium text-blue-400 hover:text-blue-300"
                >
                  Open Adaptive Schedule →
                </Link>
              </div>

              {todaysBlocks.length === 0 ? (
                <EmptyState
                  icon={<CalendarClock className="h-5 w-5" />}
                  title="No blocks committed for today"
                  description="Generate an adaptive schedule proposal or add a fixed event in Adaptive Schedule."
                  action={
                    <Link
                      to="/app/schedule"
                      className="inline-flex rounded-xl bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-500"
                    >
                      Plan Schedule
                    </Link>
                  }
                />
              ) : (
                <div className="space-y-2.5">
                  {todaysBlocks.map((block) => (
                    <GlassCard key={block.id} className="p-4">
                      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                        <div>
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-semibold text-white">
                              {block.title}
                            </span>
                            <StatusBadge value={block.status} />
                            <StatusBadge value={block.block_type} />
                          </div>
                          <p className="mt-1 text-xs text-slate-400">
                            {formatTimeInZone(block.start_time, tz)} –{" "}
                            {formatTimeInZone(block.end_time, tz)} (
                            {formatMinutes(
                              durationBetweenMinutes(block.start_time, block.end_time)
                            )}
                            )
                          </p>
                        </div>
                        {block.is_locked ? (
                          <span className="text-[11px] font-medium text-purple-300">
                            Locked
                          </span>
                        ) : null}
                      </div>
                    </GlassCard>
                  ))}
                </div>
              )}

              {/* Top Insights */}
              {overview && overview.top_insights.length > 0 ? (
                <GlassCard className="p-5" hoverGlow={false}>
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-semibold text-white">
                      Latest Productivity Insights
                    </h3>
                    <Link
                      to="/app/analytics"
                      className="text-xs text-blue-400 hover:text-blue-300"
                    >
                      View full report →
                    </Link>
                  </div>
                  <div className="mt-3 space-y-2.5">
                    {overview.top_insights.map((ins) => (
                      <div
                        key={ins.code}
                        className="rounded-xl border border-white/10 bg-slate-950/50 p-3 text-xs"
                      >
                        <p className="font-semibold text-slate-100">{ins.title}</p>
                        <p className="mt-0.5 text-slate-400">{ins.message}</p>
                      </div>
                    ))}
                  </div>
                </GlassCard>
              ) : null}
            </div>

            {/* Right Column: Deadlines + Pending & Completed Tasks */}
            <div className="space-y-6 lg:col-span-5">
              {/* Upcoming Deadlines */}
              <GlassCard className="p-5" hoverGlow={false}>
                <h2 className="text-base font-semibold text-white">
                  Upcoming Deadlines
                </h2>
                {upcomingDeadlines.length === 0 ? (
                  <p className="mt-2 text-xs text-slate-400">
                    No active tasks with deadlines.
                  </p>
                ) : (
                  <ul className="mt-3 space-y-2.5">
                    {upcomingDeadlines.map((task) => {
                      const isPast =
                        task.deadline !== null &&
                        new Date(task.deadline).getTime() < Date.now();
                      return (
                        <li
                          key={task.id}
                          className="flex items-center justify-between gap-2 rounded-xl border border-white/10 bg-slate-950/50 p-3 text-xs"
                        >
                          <div className="min-w-0">
                            <p className="truncate font-medium text-white">
                              {task.title}
                            </p>
                            <p
                              className={`mt-0.5 ${
                                isPast ? "text-rose-300" : "text-slate-400"
                              }`}
                            >
                              {formatDateTimeInZone(task.deadline, tz)}
                              {isPast ? " (Overdue)" : ""}
                            </p>
                          </div>
                          <PriorityBadge priority={task.priority} />
                        </li>
                      );
                    })}
                  </ul>
                )}
              </GlassCard>

              {/* Pending & Completed Counts + Previews */}
              <GlassCard className="p-5" hoverGlow={false}>
                <div className="flex items-center justify-between">
                  <h2 className="text-base font-semibold text-white">
                    Pending Tasks ({pendingTasks.length})
                  </h2>
                  <Link
                    to="/app/tasks"
                    className="text-xs text-blue-400 hover:text-blue-300"
                  >
                    Manage →
                  </Link>
                </div>
                {pendingTasks.length === 0 ? (
                  <p className="mt-2 text-xs text-slate-400">No pending tasks.</p>
                ) : (
                  <ul className="mt-3 space-y-2">
                    {pendingTasks.slice(0, 4).map((t) => (
                      <li
                        key={t.id}
                        className="flex items-center justify-between gap-2 rounded-xl border border-white/10 bg-slate-950/50 px-3 py-2 text-xs"
                      >
                        <span className="truncate text-slate-200">{t.title}</span>
                        <div className="flex shrink-0 items-center gap-1.5">
                          <span className="text-slate-400">
                            {formatMinutes(t.remaining_duration_minutes)}
                          </span>
                          <StatusBadge value={t.status} />
                        </div>
                      </li>
                    ))}
                  </ul>
                )}

                <div className="mt-5 border-t border-white/10 pt-4">
                  <h3 className="flex items-center gap-1.5 text-sm font-semibold text-white">
                    <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                    Recently Completed ({completedTasks.length})
                  </h3>
                  {completedTasks.length === 0 ? (
                    <p className="mt-2 text-xs text-slate-400">
                      No completed tasks yet.
                    </p>
                  ) : (
                    <ul className="mt-2.5 space-y-1.5">
                      {completedTasks.slice(0, 4).map((t) => (
                        <li
                          key={t.id}
                          className="flex items-center justify-between text-xs text-slate-400"
                        >
                          <span className="truncate text-slate-300 line-through">
                            {t.title}
                          </span>
                          <span>{formatMinutes(t.estimated_duration_minutes)}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </GlassCard>
            </div>
          </div>

          {/* Data Limitations Disclosure */}
          {overview && overview.data_limitations.length > 0 ? (
            <div className="rounded-2xl border border-slate-700/60 bg-slate-900/40 p-4 text-xs text-slate-400">
              <p className="font-semibold text-slate-300">
                Telemetry &amp; Data Coverage Notes
              </p>
              <ul className="mt-1.5 list-disc space-y-1 pl-4">
                {overview.data_limitations.map((note, idx) => (
                  <li key={idx}>{note}</li>
                ))}
              </ul>
            </div>
          ) : null}
        </div>
      )}
    </div>
  );
}
