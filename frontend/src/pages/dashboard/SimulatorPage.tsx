import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  AlertTriangle,
  FlaskConical,
  Plus,
  ShieldCheck,
  Trash2,
} from "lucide-react";
import { listTasks } from "../../api/tasks";
import { simulateWhatIf } from "../../api/whatIf";
import GlassCard from "../../components/common/GlassCard";
import {
  ErrorAlert,
  LoadingState,
  PageHeader,
} from "../../components/ui/StateFeedback";
import { StatusBadge } from "../../components/ui/StatusBadge";
import { useAuth } from "../../context/AuthContext";
import type {
  TaskPriority,
  TaskResponse,
  WhatIfHypotheticalTaskRequest,
  WhatIfInterruptionRequest,
  WhatIfSimulateResponse,
  WhatIfTaskOverrideRequest,
} from "../../types/api";
import {
  durationBetweenMinutes,
  formatDateTimeInZone,
  formatMinutes,
  formatTimeInZone,
  localDateTimeInputToUtcIso,
  utcIsoToLocalDateTimeInput,
} from "../../utils/datetime";

export default function SimulatorPage() {
  const { user } = useAuth();
  const tz = user?.timezone ?? "UTC";

  const [tasks, setTasks] = useState<TaskResponse[]>([]);
  const [loadingTasks, setLoadingTasks] = useState(true);
  const [simulating, setSimulating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<WhatIfSimulateResponse | null>(null);

  // Simulation controls
  const [horizonDays, setHorizonDays] = useState(3);
  const [replanMovable, setReplanMovable] = useState(true);

  // Overrides list + draft
  const [overrides, setOverrides] = useState<WhatIfTaskOverrideRequest[]>([]);
  const [ovTaskId, setOvTaskId] = useState("");
  const [ovDuration, setOvDuration] = useState("");
  const [ovPriority, setOvPriority] = useState<TaskPriority | "">("");
  const [ovDeadlineLocal, setOvDeadlineLocal] = useState("");
  const [ovExclude, setOvExclude] = useState(false);

  // Hypothetical tasks + draft
  const [hypTasks, setHypTasks] = useState<WhatIfHypotheticalTaskRequest[]>([]);
  const [hypTitle, setHypTitle] = useState("");
  const [hypDuration, setHypDuration] = useState("60");
  const [hypPriority, setHypPriority] = useState<TaskPriority>("HIGH");
  const [hypDeadlineLocal, setHypDeadlineLocal] = useState("");

  // Interruptions + draft
  const [interruptions, setInterruptions] = useState<WhatIfInterruptionRequest[]>([]);
  const [intrTitle, setIntrTitle] = useState("Simulated Meeting");
  const [intrStartLocal, setIntrStartLocal] = useState(() =>
    utcIsoToLocalDateTimeInput(new Date(Date.now() + 30 * 60000).toISOString())
  );
  const [intrDuration, setIntrDuration] = useState("60");

  const loadTasks = useCallback(async () => {
    setLoadingTasks(true);
    try {
      const resp = await listTasks({ limit: 100 });
      const active = resp.items.filter(
        (t) => t.status !== "COMPLETED" && t.status !== "CANCELLED"
      );
      setTasks(active);
      if (active.length > 0) setOvTaskId(active[0].id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load tasks.");
    } finally {
      setLoadingTasks(false);
    }
  }, []);

  useEffect(() => {
    void loadTasks();
  }, [loadTasks]);

  const addOverride = () => {
    if (!ovTaskId) return;
    const dur = ovDuration.trim() ? Number.parseInt(ovDuration, 10) : undefined;
    if (dur !== undefined && (Number.isNaN(dur) || dur <= 0)) {
      setError("Override duration must be positive minutes.");
      return;
    }
    const deadlineIso = ovDeadlineLocal
      ? localDateTimeInputToUtcIso(ovDeadlineLocal)
      : undefined;

    setOverrides((prev) => [
      ...prev.filter((item) => item.task_id !== ovTaskId),
      {
        task_id: ovTaskId,
        remaining_duration_minutes: dur,
        priority: ovPriority || undefined,
        deadline: deadlineIso,
        exclude_from_schedule: ovExclude,
      },
    ]);
    setOvDuration("");
    setOvPriority("");
    setOvDeadlineLocal("");
    setOvExclude(false);
    setError(null);
  };

  const addHypotheticalTask = () => {
    if (!hypTitle.trim()) return;
    const dur = Number.parseInt(hypDuration, 10);
    if (Number.isNaN(dur) || dur <= 0) {
      setError("Hypothetical task duration must be positive.");
      return;
    }
    setHypTasks((prev) => [
      ...prev,
      {
        title: hypTitle.trim(),
        duration_minutes: dur,
        priority: hypPriority,
        deadline: hypDeadlineLocal
          ? localDateTimeInputToUtcIso(hypDeadlineLocal)
          : undefined,
        splittable: true,
      },
    ]);
    setHypTitle("");
    setHypDuration("60");
    setHypDeadlineLocal("");
    setError(null);
  };

  const addInterruption = () => {
    const startUtc = localDateTimeInputToUtcIso(intrStartLocal);
    const dur = Number.parseInt(intrDuration, 10);
    if (!startUtc || Number.isNaN(dur) || dur <= 0) {
      setError("Provide valid start time and duration for interruption.");
      return;
    }
    setInterruptions((prev) => [
      ...prev,
      {
        title: intrTitle.trim() || "Hypothetical Interruption",
        start_time: startUtc,
        duration_minutes: dur,
      },
    ]);
    setError(null);
  };

  const handleRunSimulation = async (e: FormEvent) => {
    e.preventDefault();
    setSimulating(true);
    setError(null);
    try {
      const resp = await simulateWhatIf({
        horizon_days: horizonDays,
        replan_movable_blocks: replanMovable,
        task_overrides: overrides,
        hypothetical_tasks: hypTasks,
        interruptions,
      });
      setResult(resp);
    } catch (err) {
      setError(err instanceof Error ? err.message : "What-If simulation failed.");
    } finally {
      setSimulating(false);
    }
  };

  const taskTitleById = (id: string) =>
    tasks.find((t) => t.id === id)?.title ?? id.slice(0, 8);

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="In-Memory Sandbox"
        title="What-If Schedule Simulator"
        description="Experiment with task durations, priorities, deadlines, hypothetical tasks, and interruptions before deciding whether to change your schedule."
      />

      {/* Strict In-Memory Guarantee Banner */}
      <div className="flex items-start gap-3 rounded-2xl border border-cyan-400/35 bg-cyan-500/10 p-4 text-xs text-cyan-100">
        <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-cyan-300" />
        <div>
          <p className="font-semibold">
            Read-Only In-Memory Simulation (Zero Database Writes)
          </p>
          <p className="mt-0.5 text-cyan-200/80">
            Running a What-If simulation never writes to PostgreSQL, never modifies
            your committed schedule blocks, and never creates schedule proposals.
            Completed, ongoing, locked, and fixed events remain protected.
          </p>
        </div>
      </div>

      {error ? <ErrorAlert message={error} /> : null}

      {loadingTasks ? (
        <LoadingState message="Loading tasks for What-If sandbox..." />
      ) : (
        <form onSubmit={handleRunSimulation} className="space-y-6">
          <div className="grid gap-6 lg:grid-cols-3">
            {/* Override Existing Task */}
            <GlassCard className="p-5" hoverGlow={false}>
              <h2 className="text-sm font-semibold text-white">
                1. Override Existing Task
              </h2>
              <div className="mt-3 space-y-2.5 text-xs">
                <select
                  value={ovTaskId}
                  onChange={(e) => setOvTaskId(e.target.value)}
                  className="w-full rounded-xl border border-white/10 bg-slate-950/70 px-3 py-2 text-white outline-none focus:border-blue-400"
                >
                  {tasks.length === 0 ? (
                    <option value="">No active tasks</option>
                  ) : (
                    tasks.map((t) => (
                      <option key={t.id} value={t.id}>
                        {t.title} ({t.priority}, {t.remaining_duration_minutes}m)
                      </option>
                    ))
                  )}
                </select>
                <div className="grid grid-cols-2 gap-2">
                  <input
                    type="number"
                    min={1}
                    max={10080}
                    value={ovDuration}
                    onChange={(e) => setOvDuration(e.target.value)}
                    placeholder="New mins"
                    className="rounded-xl border border-white/10 bg-slate-950/70 px-3 py-2 text-white outline-none"
                  />
                  <select
                    value={ovPriority}
                    onChange={(e) =>
                      setOvPriority(e.target.value as TaskPriority | "")
                    }
                    className="rounded-xl border border-white/10 bg-slate-950/70 px-3 py-2 text-white outline-none"
                  >
                    <option value="">Keep priority</option>
                    <option value="CRITICAL">CRITICAL</option>
                    <option value="HIGH">HIGH</option>
                    <option value="MEDIUM">MEDIUM</option>
                    <option value="LOW">LOW</option>
                  </select>
                </div>
                <input
                  type="datetime-local"
                  value={ovDeadlineLocal}
                  onChange={(e) => setOvDeadlineLocal(e.target.value)}
                  className="w-full rounded-xl border border-white/10 bg-slate-950/70 px-3 py-2 text-white outline-none"
                />
                <label className="flex items-center gap-2 text-slate-300">
                  <input
                    type="checkbox"
                    checked={ovExclude}
                    onChange={(e) => setOvExclude(e.target.checked)}
                  />
                  Exclude this task from simulation
                </label>
                <button
                  type="button"
                  disabled={!ovTaskId}
                  onClick={addOverride}
                  className="inline-flex w-full items-center justify-center gap-1.5 rounded-xl border border-blue-400/35 bg-blue-500/15 py-2 font-semibold text-blue-200 hover:bg-blue-500/25 disabled:opacity-50"
                >
                  <Plus className="h-3.5 w-3.5" /> Add Override ({overrides.length})
                </button>
              </div>
              {overrides.length > 0 ? (
                <ul className="mt-3 space-y-1.5 text-[11px]">
                  {overrides.map((ov) => (
                    <li
                      key={ov.task_id}
                      className="flex items-center justify-between rounded-lg border border-white/10 bg-slate-950/60 px-2.5 py-1.5"
                    >
                      <span className="truncate text-slate-200">
                        {taskTitleById(ov.task_id)}
                        {ov.remaining_duration_minutes
                          ? ` · ${ov.remaining_duration_minutes}m`
                          : ""}
                        {ov.priority ? ` · ${ov.priority}` : ""}
                        {ov.exclude_from_schedule ? " · Excluded" : ""}
                      </span>
                      <button
                        type="button"
                        onClick={() =>
                          setOverrides((prev) =>
                            prev.filter((i) => i.task_id !== ov.task_id)
                          )
                        }
                        className="text-rose-300 hover:text-rose-200"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </li>
                  ))}
                </ul>
              ) : null}
            </GlassCard>

            {/* Hypothetical Task */}
            <GlassCard className="p-5" hoverGlow={false}>
              <h2 className="text-sm font-semibold text-white">
                2. Add Hypothetical Task
              </h2>
              <div className="mt-3 space-y-2.5 text-xs">
                <input
                  type="text"
                  value={hypTitle}
                  onChange={(e) => setHypTitle(e.target.value)}
                  placeholder="Extra Mock Interview"
                  className="w-full rounded-xl border border-white/10 bg-slate-950/70 px-3 py-2 text-white outline-none"
                />
                <div className="grid grid-cols-2 gap-2">
                  <input
                    type="number"
                    min={1}
                    max={10080}
                    value={hypDuration}
                    onChange={(e) => setHypDuration(e.target.value)}
                    placeholder="Minutes"
                    className="rounded-xl border border-white/10 bg-slate-950/70 px-3 py-2 text-white outline-none"
                  />
                  <select
                    value={hypPriority}
                    onChange={(e) =>
                      setHypPriority(e.target.value as TaskPriority)
                    }
                    className="rounded-xl border border-white/10 bg-slate-950/70 px-3 py-2 text-white outline-none"
                  >
                    <option value="CRITICAL">CRITICAL</option>
                    <option value="HIGH">HIGH</option>
                    <option value="MEDIUM">MEDIUM</option>
                    <option value="LOW">LOW</option>
                  </select>
                </div>
                <input
                  type="datetime-local"
                  value={hypDeadlineLocal}
                  onChange={(e) => setHypDeadlineLocal(e.target.value)}
                  className="w-full rounded-xl border border-white/10 bg-slate-950/70 px-3 py-2 text-white outline-none"
                />
                <button
                  type="button"
                  onClick={addHypotheticalTask}
                  className="inline-flex w-full items-center justify-center gap-1.5 rounded-xl border border-purple-400/35 bg-purple-500/15 py-2 font-semibold text-purple-200 hover:bg-purple-500/25"
                >
                  <Plus className="h-3.5 w-3.5" /> Add Hypothetical ({hypTasks.length})
                </button>
              </div>
              {hypTasks.length > 0 ? (
                <ul className="mt-3 space-y-1.5 text-[11px]">
                  {hypTasks.map((ht, idx) => (
                    <li
                      key={idx}
                      className="flex items-center justify-between rounded-lg border border-white/10 bg-slate-950/60 px-2.5 py-1.5"
                    >
                      <span className="truncate text-slate-200">
                        {ht.title} · {ht.duration_minutes}m · {ht.priority}
                      </span>
                      <button
                        type="button"
                        onClick={() =>
                          setHypTasks((prev) => prev.filter((_, i) => i !== idx))
                        }
                        className="text-rose-300"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </li>
                  ))}
                </ul>
              ) : null}
            </GlassCard>

            {/* Temporary Interruption */}
            <GlassCard className="p-5" hoverGlow={false}>
              <h2 className="text-sm font-semibold text-white">
                3. Add Temporary Interruption
              </h2>
              <div className="mt-3 space-y-2.5 text-xs">
                <input
                  type="text"
                  value={intrTitle}
                  onChange={(e) => setIntrTitle(e.target.value)}
                  placeholder="Interruption label"
                  className="w-full rounded-xl border border-white/10 bg-slate-950/70 px-3 py-2 text-white outline-none"
                />
                <input
                  type="datetime-local"
                  value={intrStartLocal}
                  onChange={(e) => setIntrStartLocal(e.target.value)}
                  className="w-full rounded-xl border border-white/10 bg-slate-950/70 px-3 py-2 text-white outline-none"
                />
                <input
                  type="number"
                  min={1}
                  max={1440}
                  value={intrDuration}
                  onChange={(e) => setIntrDuration(e.target.value)}
                  placeholder="Duration minutes"
                  className="w-full rounded-xl border border-white/10 bg-slate-950/70 px-3 py-2 text-white outline-none"
                />
                <button
                  type="button"
                  onClick={addInterruption}
                  className="inline-flex w-full items-center justify-center gap-1.5 rounded-xl border border-amber-400/35 bg-amber-500/15 py-2 font-semibold text-amber-200 hover:bg-amber-500/25"
                >
                  <Plus className="h-3.5 w-3.5" /> Add Interruption (
                  {interruptions.length})
                </button>
              </div>
              {interruptions.length > 0 ? (
                <ul className="mt-3 space-y-1.5 text-[11px]">
                  {interruptions.map((intr, idx) => (
                    <li
                      key={idx}
                      className="flex items-center justify-between rounded-lg border border-white/10 bg-slate-950/60 px-2.5 py-1.5"
                    >
                      <span className="truncate text-slate-200">
                        {intr.title} · {intr.duration_minutes}m
                      </span>
                      <button
                        type="button"
                        onClick={() =>
                          setInterruptions((prev) => prev.filter((_, i) => i !== idx))
                        }
                        className="text-rose-300"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </li>
                  ))}
                </ul>
              ) : null}
            </GlassCard>
          </div>

          {/* Simulation Controls Bar */}
          <GlassCard className="flex flex-col gap-4 p-4 sm:flex-row sm:items-center sm:justify-between" hoverGlow={false}>
            <div className="flex flex-wrap items-center gap-5 text-xs">
              <label className="flex items-center gap-2 text-slate-300">
                <span>Horizon days:</span>
                <input
                  type="number"
                  min={1}
                  max={14}
                  value={horizonDays}
                  onChange={(e) =>
                    setHorizonDays(Math.max(1, Math.min(14, Number(e.target.value) || 3)))
                  }
                  className="w-16 rounded-lg border border-white/10 bg-slate-950 px-2.5 py-1.5 text-white"
                />
              </label>
              <label className="flex items-center gap-2 text-slate-300">
                <input
                  type="checkbox"
                  checked={replanMovable}
                  onChange={(e) => setReplanMovable(e.target.checked)}
                />
                Allow replanning movable blocks
              </label>
            </div>

            <button
              type="submit"
              disabled={simulating}
              className="inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 to-purple-600 px-6 py-2.5 text-xs font-semibold text-white shadow-[0_0_24px_rgba(59,130,246,0.35)] hover:from-blue-500 hover:to-purple-500 disabled:opacity-50"
            >
              <FlaskConical className="h-4 w-4" />
              {simulating ? "Running Simulation..." : "Run What-If Simulation"}
            </button>
          </GlassCard>
        </form>
      )}

      {/* Simulation Comparison Results */}
      {result ? (
        <div className="space-y-6">
          {/* Metrics Delta Cards */}
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <GlassCard className="p-4">
              <p className="text-xs text-slate-400">Scheduled Time Impact</p>
              <p className="mt-1 text-xl font-bold text-white">
                {formatMinutes(result.metrics.simulated_scheduled_minutes)}
              </p>
              <p className="mt-1 text-xs text-slate-400">
                Baseline {formatMinutes(result.metrics.original_scheduled_minutes)} (Delta{" "}
                {result.metrics.scheduled_minutes_delta >= 0 ? "+" : ""}
                {result.metrics.scheduled_minutes_delta}m)
              </p>
            </GlassCard>

            <GlassCard className="p-4">
              <p className="text-xs text-slate-400">Block Changes</p>
              <p className="mt-1 text-xl font-bold text-white">
                +{result.metrics.added_blocks_count} / ~
                {result.metrics.moved_blocks_count} / -
                {result.metrics.removed_blocks_count}
              </p>
              <p className="mt-1 text-xs text-slate-400">
                Added · Moved · Removed
              </p>
            </GlassCard>

            <GlassCard className="p-4">
              <p className="text-xs text-slate-400">Simulated Conflicts</p>
              <p
                className={`mt-1 text-xl font-bold ${
                  result.metrics.simulated_conflicts_count > 0
                    ? "text-rose-300"
                    : "text-emerald-300"
                }`}
              >
                {result.metrics.simulated_conflicts_count}
              </p>
              <p className="mt-1 text-xs text-slate-400">
                Original conflicts: {result.metrics.original_conflicts_count}
              </p>
            </GlassCard>

            <GlassCard className="p-4">
              <p className="text-xs text-slate-400">Risks &amp; Unscheduled</p>
              <p className="mt-1 text-xl font-bold text-amber-300">
                {result.metrics.deadline_warnings_count} warnings ·{" "}
                {result.metrics.unscheduled_tasks_count} unscheduled
              </p>
            </GlassCard>
          </div>

          {/* Side-by-Side Comparison */}
          <div className="grid gap-6 lg:grid-cols-2">
            <GlassCard className="p-5" hoverGlow={false}>
              <h3 className="text-base font-semibold text-white">
                Original Schedule ({result.original_blocks.length})
              </h3>
              {result.original_blocks.length === 0 ? (
                <p className="mt-2 text-xs text-slate-400">
                  No baseline blocks in this horizon.
                </p>
              ) : (
                <ul className="mt-3 space-y-2 text-xs">
                  {result.original_blocks.map((b, idx) => (
                    <li
                      key={`${b.block_id ?? "orig"}-${idx}`}
                      className="flex items-center justify-between gap-2 rounded-xl border border-white/10 bg-slate-950/60 p-3"
                    >
                      <div>
                        <p className="font-medium text-white">{b.title}</p>
                        <p className="text-slate-400">
                          {formatDateTimeInZone(b.start_time, tz)} –{" "}
                          {formatTimeInZone(b.end_time, tz)} (
                          {durationBetweenMinutes(b.start_time, b.end_time)}m)
                        </p>
                      </div>
                      <StatusBadge value={b.block_type} />
                    </li>
                  ))}
                </ul>
              )}
            </GlassCard>

            <GlassCard className="border-blue-400/30 p-5" hoverGlow={false}>
              <h3 className="text-base font-semibold text-white">
                Simulated Schedule ({result.simulated_blocks.length})
              </h3>
              {result.simulated_blocks.length === 0 ? (
                <p className="mt-2 text-xs text-slate-400">
                  No blocks fit in the simulated horizon.
                </p>
              ) : (
                <ul className="mt-3 space-y-2 text-xs">
                  {result.simulated_blocks.map((b, idx) => (
                    <li
                      key={`${b.block_id ?? "sim"}-${idx}`}
                      className="flex items-center justify-between gap-2 rounded-xl border border-blue-400/20 bg-slate-950/60 p-3"
                    >
                      <div>
                        <p className="font-medium text-white">{b.title}</p>
                        <p className="text-blue-200">
                          {formatDateTimeInZone(b.start_time, tz)} –{" "}
                          {formatTimeInZone(b.end_time, tz)} (
                          {durationBetweenMinutes(b.start_time, b.end_time)}m)
                        </p>
                      </div>
                      <StatusBadge value={b.block_type} />
                    </li>
                  ))}
                </ul>
              )}
            </GlassCard>
          </div>

          {/* Block Diffs + Warnings + Unscheduled */}
          <GlassCard className="p-5" hoverGlow={false}>
            <h3 className="text-base font-semibold text-white">
              Block-by-Block Diff ({result.block_diffs.length})
            </h3>
            {result.block_diffs.length === 0 ? (
              <p className="mt-2 text-xs text-slate-400">No block changes.</p>
            ) : (
              <ul className="mt-3 space-y-2 text-xs">
                {result.block_diffs.map((d, idx) => (
                  <li
                    key={idx}
                    className="flex flex-col gap-1.5 rounded-xl border border-white/10 bg-slate-950/60 p-3 sm:flex-row sm:items-center sm:justify-between"
                  >
                    <div className="flex items-center gap-2">
                      <StatusBadge value={d.status} />
                      <span className="font-medium text-white">{d.title}</span>
                    </div>
                    <div className="text-slate-300">
                      {d.previous_start_time
                        ? `${formatTimeInZone(d.previous_start_time, tz)}–${formatTimeInZone(
                            d.previous_end_time,
                            tz
                          )} → `
                        : ""}
                      {d.simulated_start_time
                        ? `${formatDateTimeInZone(
                            d.simulated_start_time,
                            tz
                          )}–${formatTimeInZone(d.simulated_end_time, tz)}`
                        : "Removed from simulation"}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </GlassCard>

          {result.conflicts.length > 0 ||
          result.deadline_warnings.length > 0 ||
          result.unscheduled_tasks.length > 0 ? (
            <div className="grid gap-4 lg:grid-cols-3">
              {result.conflicts.length > 0 ? (
                <div className="rounded-2xl border border-rose-500/35 bg-rose-500/10 p-4 text-xs text-rose-200">
                  <p className="flex items-center gap-1.5 font-semibold">
                    <AlertTriangle className="h-4 w-4" /> Simulated Conflicts
                  </p>
                  <ul className="mt-2 list-disc space-y-1 pl-4">
                    {result.conflicts.map((c, idx) => (
                      <li key={idx}>
                        {c.block_a_title} overlaps {c.block_b_title} (
                        {c.overlap_minutes}m)
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}

              {result.deadline_warnings.length > 0 ? (
                <div className="rounded-2xl border border-amber-500/35 bg-amber-500/10 p-4 text-xs text-amber-200">
                  <p className="font-semibold">Deadline Warnings</p>
                  <ul className="mt-2 list-disc space-y-1 pl-4">
                    {result.deadline_warnings.map((w) => (
                      <li key={w.task_id}>{w.message}</li>
                    ))}
                  </ul>
                </div>
              ) : null}

              {result.unscheduled_tasks.length > 0 ? (
                <div className="rounded-2xl border border-slate-600/50 bg-slate-900/60 p-4 text-xs text-slate-300">
                  <p className="font-semibold text-white">Unscheduled Tasks</p>
                  <ul className="mt-2 list-disc space-y-1 pl-4">
                    {result.unscheduled_tasks.map((u) => (
                      <li key={u.task_id}>
                        <strong>{u.title}:</strong> {u.reason}
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </div>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
