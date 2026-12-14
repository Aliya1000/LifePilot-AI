import { useCallback, useEffect, useState, type FormEvent } from "react";
import { AlertTriangle, Clock, LifeBuoy, RefreshCw, Zap } from "lucide-react";
import {
  analyzeRecovery,
  getRecoveryStatus,
  reportInterruption,
  reportTaskDelay,
} from "../../api/recovery";
import { approveProposal, rejectProposal } from "../../api/schedule";
import { listTasks } from "../../api/tasks";
import GlassCard from "../../components/common/GlassCard";
import ProposalCard from "../../components/schedule/ProposalCard";
import {
  EmptyState,
  ErrorAlert,
  LoadingState,
  PageHeader,
  SuccessBanner,
} from "../../components/ui/StateFeedback";
import { PriorityBadge, StatusBadge } from "../../components/ui/StatusBadge";
import { useAuth } from "../../context/AuthContext";
import type {
  DeadlineRiskWarningResponse,
  RecoveryStatusResponse,
  TaskResponse,
  UnscheduledTaskResponse,
} from "../../types/api";
import {
  formatDateTimeInZone,
  formatMinutes,
  localDateTimeInputToUtcIso,
  utcIsoToLocalDateTimeInput,
} from "../../utils/datetime";

export default function RecoveryPage() {
  const { user } = useAuth();
  const tz = user?.timezone ?? "UTC";

  const [statusData, setStatusData] = useState<RecoveryStatusResponse | null>(null);
  const [tasks, setTasks] = useState<TaskResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Delay Form
  const [delayTaskId, setDelayTaskId] = useState("");
  const [delayMode, setDelayMode] = useState<"extra" | "remaining">("extra");
  const [delayMinutes, setDelayMinutes] = useState("30");
  const [delayReason, setDelayReason] = useState("");
  const [submittingDelay, setSubmittingDelay] = useState(false);

  // Interruption Form
  const [intrTitle, setIntrTitle] = useState("Unexpected Interruption");
  const [intrStartLocal, setIntrStartLocal] = useState(() =>
    utcIsoToLocalDateTimeInput(new Date(Date.now() + 10 * 60000).toISOString())
  );
  const [intrDuration, setIntrDuration] = useState("45");
  const [intrTaskId, setIntrTaskId] = useState("");
  const [intrNotes, setIntrNotes] = useState("");
  const [submittingIntr, setSubmittingIntr] = useState(false);

  // Analyze & Proposal Actions
  const [analyzing, setAnalyzing] = useState(false);
  const [busyProposalId, setBusyProposalId] = useState<string | null>(null);
  const [warnings, setWarnings] = useState<DeadlineRiskWarningResponse[]>([]);
  const [unscheduled, setUnscheduled] = useState<UnscheduledTaskResponse[]>([]);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [rec, tsk] = await Promise.all([
        getRecoveryStatus(),
        listTasks({ limit: 100 }),
      ]);
      setStatusData(rec);
      const activeTasks = tsk.items.filter(
        (t) => t.status !== "COMPLETED" && t.status !== "CANCELLED"
      );
      setTasks(activeTasks);
      if (activeTasks.length > 0) {
        setDelayTaskId((prev) =>
          prev && activeTasks.some((t) => t.id === prev) ? prev : activeTasks[0].id
        );
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load recovery status.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleReportDelay = async (e: FormEvent) => {
    e.preventDefault();
    if (!delayTaskId) return;
    const mins = Number.parseInt(delayMinutes, 10);
    if (Number.isNaN(mins) || mins <= 0) {
      setError("Delay minutes must be positive.");
      return;
    }

    setSubmittingDelay(true);
    setError(null);
    setSuccessMsg(null);
    try {
      const resp = await reportTaskDelay({
        task_id: delayTaskId,
        extra_minutes: delayMode === "extra" ? mins : undefined,
        new_remaining_minutes: delayMode === "remaining" ? mins : undefined,
        reason: delayReason.trim() || undefined,
      });
      setWarnings(resp.deadline_warnings);
      setUnscheduled(resp.unscheduled_tasks);
      setDelayReason("");
      setSuccessMsg(
        resp.proposal
          ? `Delay logged and PENDING recovery proposal '${resp.proposal.title}' created.`
          : "Delay logged. No schedule block reorganization needed."
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not log task delay.");
    } finally {
      setSubmittingDelay(false);
    }
  };

  const handleReportInterruption = async (e: FormEvent) => {
    e.preventDefault();
    const startUtc = localDateTimeInputToUtcIso(intrStartLocal);
    const dur = Number.parseInt(intrDuration, 10);
    if (!startUtc || Number.isNaN(dur) || dur <= 0) {
      setError("Provide a valid interruption start time and positive duration.");
      return;
    }

    setSubmittingIntr(true);
    setError(null);
    setSuccessMsg(null);
    try {
      const resp = await reportInterruption({
        title: intrTitle.trim() || "Unexpected Interruption",
        start_time: startUtc,
        duration_minutes: dur,
        affected_task_id: intrTaskId || null,
        notes: intrNotes.trim() || null,
      });
      setWarnings(resp.deadline_warnings);
      setUnscheduled(resp.unscheduled_tasks);
      setIntrNotes("");
      setSuccessMsg(
        resp.proposal
          ? `Interruption logged and PENDING recovery proposal '${resp.proposal.title}' created.`
          : "Interruption analyzed with no affected blocks requiring movement."
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not report interruption.");
    } finally {
      setSubmittingIntr(false);
    }
  };

  const handleAnalyze = async () => {
    setAnalyzing(true);
    setError(null);
    setSuccessMsg(null);
    try {
      const resp = await analyzeRecovery({ horizon_days: 3, include_missed_blocks: true });
      setWarnings(resp.deadline_warnings);
      setUnscheduled(resp.unscheduled_tasks);
      setSuccessMsg(
        resp.proposal
          ? `Generated recovery proposal '${resp.proposal.title}' for missed/delayed work.`
          : "No missed blocks or unscheduled delayed tasks require recovery right now."
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Recovery analysis failed.");
    } finally {
      setAnalyzing(false);
    }
  };

  const handleApprove = async (proposalId: string) => {
    setBusyProposalId(proposalId);
    setError(null);
    setSuccessMsg(null);
    try {
      const updated = await approveProposal(proposalId);
      setSuccessMsg(`Approved and applied recovery plan '${updated.title}'.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to approve recovery proposal.");
    } finally {
      setBusyProposalId(null);
    }
  };

  const handleReject = async (proposalId: string) => {
    setBusyProposalId(proposalId);
    setError(null);
    setSuccessMsg(null);
    try {
      const updated = await rejectProposal(proposalId);
      setSuccessMsg(`Rejected recovery plan '${updated.title}'. Saved blocks preserved.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to reject recovery proposal.");
    } finally {
      setBusyProposalId(null);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Dynamic Schedule Recovery"
        title="Recovery Center"
        description="Report task delays or unexpected interruptions cleanly. LifePilot recalculates remaining work into a PENDING recovery proposal without moving completed or locked blocks."
        actions={
          <>
            <button
              type="button"
              onClick={() => void loadAll()}
              disabled={loading}
              className="inline-flex items-center gap-2 rounded-xl border border-white/10 bg-white/5 px-3.5 py-2 text-xs font-semibold text-slate-200 hover:bg-white/10"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              Refresh
            </button>
            <button
              type="button"
              onClick={() => void handleAnalyze()}
              disabled={analyzing}
              className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-amber-500 to-orange-600 px-4 py-2 text-xs font-semibold text-white shadow hover:from-amber-400 hover:to-orange-500 disabled:opacity-50"
            >
              <Zap className="h-3.5 w-3.5" />
              {analyzing ? "Analyzing..." : "Scan & Propose Recovery"}
            </button>
          </>
        }
      />

      {error ? <ErrorAlert message={error} onRetry={() => void loadAll()} /> : null}
      {successMsg ? (
        <SuccessBanner message={successMsg} onDismiss={() => setSuccessMsg(null)} />
      ) : null}

      {/* Diagnostics Strip */}
      {loading && !statusData ? (
        <LoadingState message="Inspecting schedule for missed blocks and delays..." />
      ) : statusData ? (
        <div className="grid gap-4 sm:grid-cols-3">
          <GlassCard className="p-4">
            <p className="text-xs text-slate-400">Missed Planned Blocks</p>
            <p className="mt-1 text-2xl font-bold text-white">
              {statusData.missed_blocks.length}
            </p>
          </GlassCard>
          <GlassCard className="p-4">
            <p className="text-xs text-slate-400">Delayed Tasks</p>
            <p className="mt-1 text-2xl font-bold text-white">
              {statusData.delayed_tasks.length}
            </p>
          </GlassCard>
          <GlassCard className="p-4">
            <p className="text-xs text-slate-400">Pending Recovery Proposals</p>
            <p className="mt-1 text-2xl font-bold text-amber-300">
              {statusData.pending_recovery_proposals.length}
            </p>
          </GlassCard>
        </div>
      ) : null}

      {/* Delay & Interruption Forms */}
      <div className="grid gap-6 lg:grid-cols-2">
        {/* Report Delay */}
        <GlassCard className="p-5" hoverGlow={false}>
          <h2 className="flex items-center gap-2 text-base font-semibold text-white">
            <Clock className="h-4 w-4 text-amber-400" />
            Report Task Delay
          </h2>
          <p className="mt-1 text-xs text-slate-400">
            Update remaining minutes on an active task and generate an approval-first
            recovery proposal.
          </p>

          <form onSubmit={handleReportDelay} className="mt-4 space-y-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300">
                Active Task *
              </label>
              <select
                required
                value={delayTaskId}
                onChange={(e) => setDelayTaskId(e.target.value)}
                className="w-full rounded-xl border border-white/10 bg-slate-950/70 px-3 py-2 text-sm text-white outline-none focus:border-blue-400"
              >
                {tasks.length === 0 ? (
                  <option value="">No active tasks available</option>
                ) : (
                  tasks.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.title} ({formatMinutes(t.remaining_duration_minutes)} left)
                    </option>
                  ))
                )}
              </select>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">
                  Adjustment Mode
                </label>
                <select
                  value={delayMode}
                  onChange={(e) =>
                    setDelayMode(e.target.value as "extra" | "remaining")
                  }
                  className="w-full rounded-xl border border-white/10 bg-slate-950/70 px-3 py-2 text-sm text-white outline-none focus:border-blue-400"
                >
                  <option value="extra">Add extra minutes</option>
                  <option value="remaining">Set total remaining minutes</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">
                  Minutes *
                </label>
                <input
                  type="number"
                  required
                  min={1}
                  max={10080}
                  value={delayMinutes}
                  onChange={(e) => setDelayMinutes(e.target.value)}
                  className="w-full rounded-xl border border-white/10 bg-slate-950/70 px-3 py-2 text-sm text-white outline-none focus:border-blue-400"
                />
              </div>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300">
                Reason (optional)
              </label>
              <input
                type="text"
                maxLength={500}
                value={delayReason}
                onChange={(e) => setDelayReason(e.target.value)}
                placeholder="Debugging dependency conflict took longer"
                className="w-full rounded-xl border border-white/10 bg-slate-950/70 px-3 py-2 text-sm text-white outline-none focus:border-blue-400"
              />
            </div>

            <button
              type="submit"
              disabled={submittingDelay || tasks.length === 0}
              className="w-full rounded-xl bg-gradient-to-r from-blue-600 to-purple-600 py-2.5 text-xs font-semibold text-white hover:from-blue-500 hover:to-purple-500 disabled:opacity-50"
            >
              {submittingDelay ? "Calculating Recovery..." : "Log Delay & Propose Recovery"}
            </button>
          </form>
        </GlassCard>

        {/* Report Interruption */}
        <GlassCard className="p-5" hoverGlow={false}>
          <h2 className="flex items-center gap-2 text-base font-semibold text-white">
            <AlertTriangle className="h-4 w-4 text-rose-400" />
            Report Unexpected Interruption
          </h2>
          <p className="mt-1 text-xs text-slate-400">
            Carve out an unavailable window and reschedule displaced movable blocks
            around it.
          </p>

          <form onSubmit={handleReportInterruption} className="mt-4 space-y-3">
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">
                  Interruption Title *
                </label>
                <input
                  type="text"
                  required
                  value={intrTitle}
                  onChange={(e) => setIntrTitle(e.target.value)}
                  className="w-full rounded-xl border border-white/10 bg-slate-950/70 px-3 py-2 text-sm text-white outline-none focus:border-blue-400"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">
                  Duration (minutes) *
                </label>
                <input
                  type="number"
                  required
                  min={1}
                  max={1440}
                  value={intrDuration}
                  onChange={(e) => setIntrDuration(e.target.value)}
                  className="w-full rounded-xl border border-white/10 bg-slate-950/70 px-3 py-2 text-sm text-white outline-none focus:border-blue-400"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">
                  Start Time (Local) *
                </label>
                <input
                  type="datetime-local"
                  required
                  value={intrStartLocal}
                  onChange={(e) => setIntrStartLocal(e.target.value)}
                  className="w-full rounded-xl border border-white/10 bg-slate-950/70 px-3 py-2 text-sm text-white outline-none focus:border-blue-400"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">
                  Affected Task (optional)
                </label>
                <select
                  value={intrTaskId}
                  onChange={(e) => setIntrTaskId(e.target.value)}
                  className="w-full rounded-xl border border-white/10 bg-slate-950/70 px-3 py-2 text-sm text-white outline-none focus:border-blue-400"
                >
                  <option value="">None specified</option>
                  {tasks.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.title}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300">
                Notes (optional)
              </label>
              <input
                type="text"
                maxLength={500}
                value={intrNotes}
                onChange={(e) => setIntrNotes(e.target.value)}
                placeholder="Urgent family errand or advisor sync"
                className="w-full rounded-xl border border-white/10 bg-slate-950/70 px-3 py-2 text-sm text-white outline-none focus:border-blue-400"
              />
            </div>

            <button
              type="submit"
              disabled={submittingIntr}
              className="w-full rounded-xl border border-rose-400/35 bg-rose-500/20 py-2.5 text-xs font-semibold text-rose-100 hover:bg-rose-500/30 disabled:opacity-50"
            >
              {submittingIntr
                ? "Calculating Recovery..."
                : "Report Interruption & Propose Recovery"}
            </button>
          </form>
        </GlassCard>
      </div>

      {/* Warnings / Unscheduled */}
      {warnings.length > 0 || unscheduled.length > 0 ? (
        <div className="grid gap-4 lg:grid-cols-2">
          {warnings.length > 0 ? (
            <div className="rounded-2xl border border-amber-500/35 bg-amber-500/10 p-4 text-xs text-amber-200">
              <p className="font-semibold">Recovery Deadline Risks</p>
              <ul className="mt-1.5 list-disc space-y-1 pl-4">
                {warnings.map((w) => (
                  <li key={w.task_id}>{w.message}</li>
                ))}
              </ul>
            </div>
          ) : null}
          {unscheduled.length > 0 ? (
            <div className="rounded-2xl border border-slate-600/50 bg-slate-900/60 p-4 text-xs text-slate-300">
              <p className="font-semibold text-white">Could Not Fully Fit</p>
              <ul className="mt-1.5 list-disc space-y-1 pl-4">
                {unscheduled.map((u) => (
                  <li key={u.task_id}>
                    <strong>{u.title}:</strong> {u.reason}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </div>
      ) : null}

      {/* Pending Recovery Proposals */}
      <section className="space-y-3">
        <h2 className="text-lg font-semibold text-white">
          Pending Recovery Proposals ({statusData?.pending_recovery_proposals.length ?? 0})
        </h2>
        {!statusData || statusData.pending_recovery_proposals.length === 0 ? (
          <EmptyState
            icon={<LifeBuoy className="h-5 w-5" />}
            title="No pending recovery proposals"
            description="Report a delay, interruption, or scan for missed blocks to generate a recovery proposal."
          />
        ) : (
          <div className="space-y-4">
            {statusData.pending_recovery_proposals.map((proposal) => (
              <ProposalCard
                key={proposal.id}
                proposal={proposal}
                timezone={tz}
                busyProposalId={busyProposalId}
                onApprove={(id) => void handleApprove(id)}
                onReject={(id) => void handleReject(id)}
              />
            ))}
          </div>
        )}
      </section>

      {/* Missed Blocks & Delayed Tasks Diagnostics */}
      {statusData &&
      (statusData.missed_blocks.length > 0 || statusData.delayed_tasks.length > 0) ? (
        <div className="grid gap-6 lg:grid-cols-2">
          <GlassCard className="p-5" hoverGlow={false}>
            <h3 className="text-sm font-semibold text-white">
              Missed Planned Blocks ({statusData.missed_blocks.length})
            </h3>
            {statusData.missed_blocks.length === 0 ? (
              <p className="mt-2 text-xs text-slate-400">None detected.</p>
            ) : (
              <ul className="mt-3 space-y-2 text-xs">
                {statusData.missed_blocks.map((b) => (
                  <li
                    key={b.id}
                    className="flex items-center justify-between rounded-xl border border-rose-500/25 bg-rose-500/10 p-3"
                  >
                    <span className="font-medium text-white">{b.title}</span>
                    <span className="text-rose-200">
                      {formatDateTimeInZone(b.start_time, tz)}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </GlassCard>

          <GlassCard className="p-5" hoverGlow={false}>
            <h3 className="text-sm font-semibold text-white">
              Tasks Marked DELAYED ({statusData.delayed_tasks.length})
            </h3>
            {statusData.delayed_tasks.length === 0 ? (
              <p className="mt-2 text-xs text-slate-400">None currently delayed.</p>
            ) : (
              <ul className="mt-3 space-y-2 text-xs">
                {statusData.delayed_tasks.map((t) => (
                  <li
                    key={t.id}
                    className="flex items-center justify-between gap-2 rounded-xl border border-amber-500/25 bg-amber-500/10 p-3"
                  >
                    <div>
                      <p className="font-medium text-white">{t.title}</p>
                      <p className="text-amber-200">
                        Remaining: {formatMinutes(t.remaining_duration_minutes)}
                      </p>
                    </div>
                    <div className="flex items-center gap-1.5">
                      <PriorityBadge priority={t.priority} />
                      <StatusBadge value={t.status} />
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </GlassCard>
        </div>
      ) : null}
    </div>
  );
}
