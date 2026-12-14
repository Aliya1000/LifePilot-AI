import type {
  BlockStatus,
  BlockType,
  ProposalActionType,
  ProposalStatus,
  SimulationDiffStatus,
  TaskPriority,
  TaskStatus,
} from "../../types/api";

const PRIORITY_STYLES: Record<TaskPriority, string> = {
  CRITICAL: "border-rose-500/40 bg-rose-500/15 text-rose-300",
  HIGH: "border-amber-500/40 bg-amber-500/15 text-amber-300",
  MEDIUM: "border-blue-500/40 bg-blue-500/15 text-blue-300",
  LOW: "border-slate-500/40 bg-slate-500/15 text-slate-300",
};

const STATUS_STYLES: Record<
  TaskStatus | BlockStatus | ProposalStatus | SimulationDiffStatus | ProposalActionType | BlockType,
  string
> = {
  TODO: "border-slate-500/40 bg-slate-500/15 text-slate-300",
  SCHEDULED: "border-sky-500/40 bg-sky-500/15 text-sky-300",
  PLANNED: "border-sky-500/40 bg-sky-500/15 text-sky-300",
  IN_PROGRESS: "border-indigo-500/40 bg-indigo-500/15 text-indigo-300",
  DELAYED: "border-amber-500/40 bg-amber-500/15 text-amber-300",
  MISSED: "border-rose-500/40 bg-rose-500/15 text-rose-300",
  COMPLETED: "border-emerald-500/40 bg-emerald-500/15 text-emerald-300",
  CANCELLED: "border-slate-600/50 bg-slate-700/25 text-slate-400",
  PENDING: "border-amber-400/45 bg-amber-500/15 text-amber-200",
  APPROVED: "border-emerald-500/40 bg-emerald-500/15 text-emerald-300",
  REJECTED: "border-rose-500/40 bg-rose-500/15 text-rose-300",
  EXPIRED: "border-slate-600/40 bg-slate-700/25 text-slate-400",
  CREATE: "border-emerald-500/40 bg-emerald-500/15 text-emerald-300",
  ADDED: "border-emerald-500/40 bg-emerald-500/15 text-emerald-300",
  MOVE: "border-blue-500/40 bg-blue-500/15 text-blue-300",
  MOVED: "border-blue-500/40 bg-blue-500/15 text-blue-300",
  CANCEL: "border-rose-500/40 bg-rose-500/15 text-rose-300",
  REMOVED: "border-rose-500/40 bg-rose-500/15 text-rose-300",
  UNCHANGED: "border-slate-600/40 bg-slate-800/40 text-slate-400",
  TASK: "border-blue-500/35 bg-blue-500/10 text-blue-200",
  FIXED_EVENT: "border-purple-500/40 bg-purple-500/15 text-purple-200",
  BREAK: "border-teal-500/40 bg-teal-500/15 text-teal-200",
  EXTERNAL_CALENDAR: "border-slate-500/40 bg-slate-500/15 text-slate-300",
};

export function PriorityBadge({ priority }: { priority: TaskPriority }) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-semibold tracking-wide ${PRIORITY_STYLES[priority]}`}
    >
      {priority}
    </span>
  );
}

export function StatusBadge({
  value,
}: {
  value:
    | TaskStatus
    | BlockStatus
    | ProposalStatus
    | SimulationDiffStatus
    | ProposalActionType
    | BlockType;
}) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-semibold tracking-wide ${
        STATUS_STYLES[value] ?? "border-white/15 bg-white/5 text-slate-300"
      }`}
    >
      {value.replace(/_/g, " ")}
    </span>
  );
}
