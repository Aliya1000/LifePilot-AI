import { ArrowRight, Check, Clock, X } from "lucide-react";
import GlassCard from "../common/GlassCard";
import { StatusBadge } from "../ui/StatusBadge";
import type { ScheduleProposalResponse } from "../../types/api";
import { formatDateTimeInZone, formatTimeInZone } from "../../utils/datetime";

interface ProposalCardProps {
  proposal: ScheduleProposalResponse;
  timezone: string;
  busyProposalId: string | null;
  onApprove: (proposalId: string) => void;
  onReject: (proposalId: string) => void;
}

/**
 * Reusable approval-first card used across Adaptive Schedule and Recovery Center.
 */
export default function ProposalCard({
  proposal,
  timezone,
  busyProposalId,
  onApprove,
  onReject,
}: ProposalCardProps) {
  const isBusy = busyProposalId === proposal.id;
  const isPending = proposal.status === "PENDING";

  return (
    <GlassCard className="p-5" hoverGlow={isPending}>
      <div className="flex flex-col gap-3 border-b border-white/10 pb-4 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-base font-semibold text-white">{proposal.title}</h3>
            <StatusBadge value={proposal.status} />
            <span className="rounded-full border border-purple-400/30 bg-purple-500/10 px-2.5 py-0.5 text-[11px] font-medium text-purple-200">
              {proposal.proposal_type.replace(/_/g, " ")}
            </span>
          </div>
          {proposal.description ? (
            <p className="mt-1.5 text-xs text-slate-400">{proposal.description}</p>
          ) : null}
          <p className="mt-1.5 flex items-center gap-1.5 text-[11px] text-slate-500">
            <Clock className="h-3.5 w-3.5" />
            Proposed {formatDateTimeInZone(proposal.created_at, timezone)}
            {proposal.decision_at
              ? ` · Decided ${formatDateTimeInZone(proposal.decision_at, timezone)}`
              : ""}
          </p>
        </div>

        {isPending ? (
          <div className="flex shrink-0 items-center gap-2">
            <button
              type="button"
              disabled={isBusy}
              onClick={() => onReject(proposal.id)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-rose-500/35 bg-rose-500/10 px-3.5 py-2 text-xs font-semibold text-rose-200 transition hover:bg-rose-500/20 disabled:opacity-50"
            >
              <X className="h-3.5 w-3.5" />
              Reject
            </button>
            <button
              type="button"
              disabled={isBusy}
              onClick={() => onApprove(proposal.id)}
              className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-r from-emerald-600 to-teal-600 px-3.5 py-2 text-xs font-semibold text-white shadow-[0_0_20px_rgba(16,185,129,0.28)] transition hover:from-emerald-500 hover:to-teal-500 disabled:opacity-50"
            >
              <Check className="h-3.5 w-3.5" />
              {isBusy ? "Processing..." : "Approve & Apply"}
            </button>
          </div>
        ) : null}
      </div>

      {proposal.items.length === 0 ? (
        <p className="pt-3 text-xs text-slate-400">No schedule block items attached.</p>
      ) : (
        <ul className="mt-3 space-y-2">
          {proposal.items.map((item) => (
            <li
              key={item.id}
              className="flex flex-col gap-2 rounded-xl border border-white/10 bg-slate-950/50 px-3.5 py-2.5 text-xs sm:flex-row sm:items-center sm:justify-between"
            >
              <div className="flex flex-wrap items-center gap-2">
                <StatusBadge value={item.action_type} />
                <span className="font-medium text-slate-100">{item.title}</span>
                {item.reason ? (
                  <span className="text-slate-400">· {item.reason}</span>
                ) : null}
              </div>

              <div className="flex flex-wrap items-center gap-2 text-slate-300">
                {item.previous_start_time && item.previous_end_time ? (
                  <span className="text-slate-400 line-through">
                    {formatDateTimeInZone(item.previous_start_time, timezone)} –{" "}
                    {formatTimeInZone(item.previous_end_time, timezone)}
                  </span>
                ) : null}
                {item.previous_start_time && item.proposed_start_time ? (
                  <ArrowRight className="h-3.5 w-3.5 text-blue-400" />
                ) : null}
                {item.proposed_start_time && item.proposed_end_time ? (
                  <span className="font-medium text-blue-300">
                    {formatDateTimeInZone(item.proposed_start_time, timezone)} –{" "}
                    {formatTimeInZone(item.proposed_end_time, timezone)}
                  </span>
                ) : item.action_type === "CANCEL" ? (
                  <span className="font-medium text-rose-300">Block cancelled</span>
                ) : null}
              </div>
            </li>
          ))}
        </ul>
      )}
    </GlassCard>
  );
}
