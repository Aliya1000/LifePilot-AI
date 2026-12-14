import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  AlertTriangle,
  CalendarPlus,
  Lock,
  Play,
  RefreshCw,
  Trash2,
} from "lucide-react";
import {
  approveProposal,
  createScheduleBlock,
  deleteScheduleBlock,
  generateSchedule,
  getScheduleConflicts,
  listProposals,
  listScheduleBlocks,
  rejectProposal,
} from "../../api/schedule";
import GlassCard from "../../components/common/GlassCard";
import ProposalCard from "../../components/schedule/ProposalCard";
import {
  EmptyState,
  ErrorAlert,
  LoadingState,
  PageHeader,
  SuccessBanner,
} from "../../components/ui/StateFeedback";
import { StatusBadge } from "../../components/ui/StatusBadge";
import { useAuth } from "../../context/AuthContext";
import type {
  BlockType,
  DeadlineRiskWarningResponse,
  ScheduleBlockResponse,
  ScheduleConflictResponse,
  ScheduleProposalResponse,
  UnscheduledTaskResponse,
} from "../../types/api";
import {
  durationBetweenMinutes,
  formatDateTimeInZone,
  formatMinutes,
  formatTimeInZone,
  localDateTimeInputToUtcIso,
} from "../../utils/datetime";

export default function SchedulePage() {
  const { user } = useAuth();
  const tz = user?.timezone ?? "UTC";

  const [blocks, setBlocks] = useState<ScheduleBlockResponse[]>([]);
  const [conflicts, setConflicts] = useState<ScheduleConflictResponse[]>([]);
  const [proposals, setProposals] = useState<ScheduleProposalResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Schedule generator state
  const [horizonDays, setHorizonDays] = useState(3);
  const [proposalTitle, setProposalTitle] = useState("");
  const [generating, setGenerating] = useState(false);
  const [unscheduledTasks, setUnscheduledTasks] = useState<UnscheduledTaskResponse[]>([]);
  const [deadlineWarnings, setDeadlineWarnings] = useState<DeadlineRiskWarningResponse[]>([]);

  // Proposal actions
  const [busyProposalId, setBusyProposalId] = useState<string | null>(null);

  // Fixed event creator
  const [blockTitle, setBlockTitle] = useState("");
  const [blockStartLocal, setBlockStartLocal] = useState("");
  const [blockEndLocal, setBlockEndLocal] = useState("");
  const [blockType, setBlockType] = useState<BlockType>("FIXED_EVENT");
  const [creatingBlock, setCreatingBlock] = useState(false);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [blk, conf, props] = await Promise.all([
        listScheduleBlocks(),
        getScheduleConflicts(),
        listProposals(),
      ]);
      const sortedBlocks = [...blk].sort(
        (a, b) => new Date(a.start_time).getTime() - new Date(b.start_time).getTime()
      );
      setBlocks(sortedBlocks);
      setConflicts(conf);
      setProposals(props);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load schedule.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleGenerate = async (e: FormEvent) => {
    e.preventDefault();
    setGenerating(true);
    setError(null);
    setSuccessMsg(null);
    try {
      const resp = await generateSchedule({
        horizon_days: horizonDays,
        title: proposalTitle.trim() || undefined,
      });
      setUnscheduledTasks(resp.unscheduled_tasks);
      setDeadlineWarnings(resp.deadline_warnings);
      setSuccessMsg(
        resp.proposal
          ? `Created PENDING proposal '${resp.proposal.title}'. Review and approve below to apply changes.`
          : "Generation finished with no new schedule blocks proposed."
      );
      setProposalTitle("");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate schedule.");
    } finally {
      setGenerating(false);
    }
  };

  const handleCreateFixedBlock = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccessMsg(null);
    const startUtc = localDateTimeInputToUtcIso(blockStartLocal);
    const endUtc = localDateTimeInputToUtcIso(blockEndLocal);
    if (!startUtc || !endUtc) {
      setError("Please select valid local start and end times.");
      return;
    }
    setCreatingBlock(true);
    try {
      await createScheduleBlock({
        title: blockTitle.trim(),
        start_time: startUtc,
        end_time: endUtc,
        block_type: blockType,
        is_locked: true,
      });
      setBlockTitle("");
      setBlockStartLocal("");
      setBlockEndLocal("");
      setSuccessMsg("Committed locked block to schedule.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add schedule block.");
    } finally {
      setCreatingBlock(false);
    }
  };

  const handleDeleteBlock = async (blockId: string) => {
    setError(null);
    try {
      await deleteScheduleBlock(blockId);
      setSuccessMsg("Removed schedule block.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete block.");
    }
  };

  const handleApprove = async (proposalId: string) => {
    setBusyProposalId(proposalId);
    setError(null);
    setSuccessMsg(null);
    try {
      const updated = await approveProposal(proposalId);
      setSuccessMsg(`Approved and applied '${updated.title}' atomically.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not approve proposal.");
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
      setSuccessMsg(`Rejected '${updated.title}'. Saved schedule unchanged.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reject proposal.");
    } finally {
      setBusyProposalId(null);
    }
  };

  const pendingProposals = proposals.filter((p) => p.status === "PENDING");
  const historicalProposals = proposals.filter((p) => p.status !== "PENDING");

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Deterministic Scheduler"
        title="Adaptive Schedule & Proposals"
        description="Generate deterministic conflict-free schedule proposals and review pending changes before committing anything to your calendar."
        actions={
          <button
            type="button"
            onClick={() => void loadAll()}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-xl border border-white/10 bg-white/5 px-3.5 py-2 text-xs font-semibold text-slate-200 hover:bg-white/10"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
        }
      />

      {error ? <ErrorAlert message={error} onRetry={() => void loadAll()} /> : null}
      {successMsg ? (
        <SuccessBanner message={successMsg} onDismiss={() => setSuccessMsg(null)} />
      ) : null}

      {/* Active Conflict Alert */}
      {conflicts.length > 0 ? (
        <div className="rounded-2xl border border-rose-500/40 bg-rose-500/10 p-4 text-xs text-rose-200">
          <p className="flex items-center gap-2 font-semibold">
            <AlertTriangle className="h-4 w-4 text-rose-400" />
            {conflicts.length} scheduling conflict(s) detected on saved blocks:
          </p>
          <ul className="mt-2 list-disc space-y-1 pl-5">
            {conflicts.map((c, idx) => (
              <li key={idx}>
                <strong>{c.block_a_title}</strong> overlaps{" "}
                <strong>{c.block_b_title}</strong> by {c.overlap_minutes}m
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {/* Generator & Fixed Block Grid */}
      <div className="grid gap-6 lg:grid-cols-2">
        {/* Generate Adaptive Proposal */}
        <GlassCard className="p-5" hoverGlow={false}>
          <h2 className="flex items-center gap-2 text-base font-semibold text-white">
            <Play className="h-4 w-4 text-blue-400" />
            Generate Schedule Proposal
          </h2>
          <p className="mt-1 text-xs text-slate-400">
            Creates a PENDING proposal respecting deadlines, priorities, buffers,
            working hours, and a 5-minute approval lead time.
          </p>

          <form onSubmit={handleGenerate} className="mt-4 space-y-3">
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">
                  Horizon (1–14 days)
                </label>
                <input
                  type="number"
                  min={1}
                  max={14}
                  value={horizonDays}
                  onChange={(e) =>
                    setHorizonDays(Math.max(1, Math.min(14, Number(e.target.value) || 3)))
                  }
                  className="w-full rounded-xl border border-white/10 bg-slate-950/70 px-3 py-2 text-sm text-white outline-none focus:border-blue-400"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">
                  Proposal Label (optional)
                </label>
                <input
                  type="text"
                  maxLength={200}
                  value={proposalTitle}
                  onChange={(e) => setProposalTitle(e.target.value)}
                  placeholder="Sprint Focus Plan"
                  className="w-full rounded-xl border border-white/10 bg-slate-950/70 px-3 py-2 text-sm text-white outline-none focus:border-blue-400"
                />
              </div>
            </div>
            <button
              type="submit"
              disabled={generating}
              className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 to-purple-600 py-2.5 text-xs font-semibold text-white shadow-[0_0_20px_rgba(59,130,246,0.3)] hover:from-blue-500 hover:to-purple-500 disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5" />
              {generating ? "Generating Proposal..." : "Generate PENDING Proposal"}
            </button>
          </form>
        </GlassCard>

        {/* Add Locked / Fixed Event Block */}
        <GlassCard className="p-5" hoverGlow={false}>
          <h2 className="flex items-center gap-2 text-base font-semibold text-white">
            <CalendarPlus className="h-4 w-4 text-purple-400" />
            Add Fixed / Locked Event
          </h2>
          <p className="mt-1 text-xs text-slate-400">
            Protected time blocks (classes, meetings, breaks) that the scheduler
            and recovery engine will never move or overlap.
          </p>

          <form onSubmit={handleCreateFixedBlock} className="mt-4 space-y-3">
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">
                  Title *
                </label>
                <input
                  type="text"
                  required
                  value={blockTitle}
                  onChange={(e) => setBlockTitle(e.target.value)}
                  placeholder="DBMS Lecture"
                  className="w-full rounded-xl border border-white/10 bg-slate-950/70 px-3 py-2 text-sm text-white outline-none focus:border-blue-400"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">
                  Block Type
                </label>
                <select
                  value={blockType}
                  onChange={(e) => setBlockType(e.target.value as BlockType)}
                  className="w-full rounded-xl border border-white/10 bg-slate-950/70 px-3 py-2 text-sm text-white outline-none focus:border-blue-400"
                >
                  <option value="FIXED_EVENT">FIXED_EVENT</option>
                  <option value="BREAK">BREAK</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">
                  Start (Local) *
                </label>
                <input
                  type="datetime-local"
                  required
                  value={blockStartLocal}
                  onChange={(e) => setBlockStartLocal(e.target.value)}
                  className="w-full rounded-xl border border-white/10 bg-slate-950/70 px-3 py-2 text-sm text-white outline-none focus:border-blue-400"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">
                  End (Local) *
                </label>
                <input
                  type="datetime-local"
                  required
                  value={blockEndLocal}
                  onChange={(e) => setBlockEndLocal(e.target.value)}
                  className="w-full rounded-xl border border-white/10 bg-slate-950/70 px-3 py-2 text-sm text-white outline-none focus:border-blue-400"
                />
              </div>
            </div>
            <button
              type="submit"
              disabled={creatingBlock}
              className="w-full rounded-xl border border-purple-400/35 bg-purple-500/20 py-2.5 text-xs font-semibold text-purple-100 hover:bg-purple-500/30 disabled:opacity-50"
            >
              {creatingBlock ? "Saving Block..." : "Add Protected Block"}
            </button>
          </form>
        </GlassCard>
      </div>

      {/* Deadline Warnings & Unscheduled Tasks from Last Run */}
      {deadlineWarnings.length > 0 || unscheduledTasks.length > 0 ? (
        <div className="grid gap-4 lg:grid-cols-2">
          {deadlineWarnings.length > 0 ? (
            <div className="rounded-2xl border border-amber-500/35 bg-amber-500/10 p-4 text-xs text-amber-200">
              <p className="font-semibold">Deadline Risk Warnings</p>
              <ul className="mt-2 list-disc space-y-1 pl-4">
                {deadlineWarnings.map((w) => (
                  <li key={w.task_id}>
                    <strong>{w.title}:</strong> {w.message}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}

          {unscheduledTasks.length > 0 ? (
            <div className="rounded-2xl border border-slate-600/50 bg-slate-900/60 p-4 text-xs text-slate-300">
              <p className="font-semibold text-white">Unscheduled Task Details</p>
              <ul className="mt-2 list-disc space-y-1 pl-4">
                {unscheduledTasks.map((u) => (
                  <li key={u.task_id}>
                    <strong>{u.title}</strong> ({u.unscheduled_minutes}m left):{" "}
                    {u.reason}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </div>
      ) : null}

      {/* Pending Proposals Section */}
      <section className="space-y-3">
        <h2 className="text-lg font-semibold text-white">
          Pending Proposals ({pendingProposals.length})
        </h2>
        {pendingProposals.length === 0 ? (
          <EmptyState
            title="No pending schedule proposals"
            description="Click 'Generate PENDING Proposal' above to let LifePilot build an adaptive plan awaiting your approval."
          />
        ) : (
          <div className="space-y-4">
            {pendingProposals.map((proposal) => (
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

      {/* Chronological Saved Schedule Blocks */}
      <section className="space-y-3">
        <h2 className="text-lg font-semibold text-white">
          Committed Schedule Blocks ({blocks.length})
        </h2>
        {loading ? (
          <LoadingState message="Loading schedule timeline..." />
        ) : blocks.length === 0 ? (
          <EmptyState
            title="Your committed schedule is empty"
            description="Approve a generated proposal or add a fixed event to populate your chronological schedule."
          />
        ) : (
          <div className="space-y-2.5">
            {blocks.map((block) => (
              <GlassCard key={block.id} className="p-4">
                <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold text-white">
                        {block.title}
                      </span>
                      <StatusBadge value={block.status} />
                      <StatusBadge value={block.block_type} />
                      {block.is_locked ? (
                        <span className="inline-flex items-center gap-1 text-[11px] text-purple-300">
                          <Lock className="h-3 w-3" /> Locked
                        </span>
                      ) : null}
                    </div>
                    <p className="mt-1 text-xs text-slate-400">
                      {formatDateTimeInZone(block.start_time, tz)} –{" "}
                      {formatTimeInZone(block.end_time, tz)} (
                      {formatMinutes(
                        durationBetweenMinutes(block.start_time, block.end_time)
                      )}
                      )
                    </p>
                  </div>

                  {block.status !== "COMPLETED" && block.status !== "IN_PROGRESS" ? (
                    <button
                      type="button"
                      onClick={() => void handleDeleteBlock(block.id)}
                      className="inline-flex items-center gap-1 self-start rounded-lg border border-rose-500/30 bg-rose-500/10 px-2.5 py-1.5 text-xs font-medium text-rose-300 hover:bg-rose-500/20 sm:self-center"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      Remove
                    </button>
                  ) : null}
                </div>
              </GlassCard>
            ))}
          </div>
        )}
      </section>

      {/* Recent Proposal History */}
      {historicalProposals.length > 0 ? (
        <section className="space-y-3">
          <h2 className="text-base font-semibold text-slate-300">
            Recent Proposal Decisions ({historicalProposals.length})
          </h2>
          <div className="space-y-3">
            {historicalProposals.slice(0, 5).map((proposal) => (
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
        </section>
      ) : null}
    </div>
  );
}
