import { AlertTriangle, Check, Sparkles, X } from "lucide-react";
import GlassCard from "../common/GlassCard";
import { FadeInUp } from "../common/MotionPrimitives";
import SectionHeader from "../common/SectionHeader";

const staticProblems = [
  "Flat checklists ignore how many hours you actually have left today.",
  "One unexpected delay or class overrun breaks your entire day's plan.",
  "Deadlines collide silently until it is already too late to finish.",
  "You spend more energy reorganizing your calendar than doing real work.",
];

const adaptiveSolutions = [
  "Converts natural language into realistic, time-blocked daily plans.",
  "Detects overlapping commitments and flags deadline risks immediately.",
  "Proposes calm recovery schedules when tasks run late—never auto-overwriting.",
  "Simulates What-If scenarios before you commit to new responsibilities.",
];

/**
 * Compares rigid traditional task apps with LifePilot AI's adaptive engine.
 */
export default function ProblemSolutionSection() {
  return (
    <section
      id="problem-solution"
      className="relative mx-auto max-w-7xl px-4 py-20 sm:px-6 lg:px-8 lg:py-28"
    >
      <FadeInUp>
        <SectionHeader
          badge="Why Adaptive Planning"
          title="Static to-do lists break the moment"
          highlight="real life happens."
          subtitle="Ordinary task managers only store checkboxes. LifePilot AI treats your time, deadlines, and interruptions as a living system—always keeping you in control."
        />
      </FadeInUp>

      <div className="mt-14 grid gap-6 lg:grid-cols-2">
        <FadeInUp delay={0.05}>
          <GlassCard className="h-full border-rose-500/20 bg-slate-900/40 p-7 sm:p-8" hoverGlow={false}>
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-rose-500/30 bg-rose-500/10 text-rose-400">
                <AlertTriangle className="h-5 w-5" />
              </div>
              <div>
                <p className="text-xs font-semibold uppercase tracking-wider text-rose-400">
                  The Problem
                </p>
                <h3 className="text-xl font-bold text-white">
                  Ordinary Task Managers
                </h3>
              </div>
            </div>

            <ul className="mt-6 space-y-4">
              {staticProblems.map((item) => (
                <li key={item} className="flex items-start gap-3 text-sm text-slate-300 sm:text-base">
                  <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-rose-500/15 text-rose-400">
                    <X className="h-3.5 w-3.5" />
                  </span>
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          </GlassCard>
        </FadeInUp>

        <FadeInUp delay={0.12}>
          <GlassCard className="h-full border-blue-500/30 bg-gradient-to-br from-blue-950/35 via-slate-900/60 to-purple-950/35 p-7 sm:p-8">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-blue-400/30 bg-blue-500/15 text-blue-300">
                <Sparkles className="h-5 w-5" />
              </div>
              <div>
                <p className="text-xs font-semibold uppercase tracking-wider text-blue-300">
                  The LifePilot Way
                </p>
                <h3 className="text-xl font-bold text-white">
                  Adaptive AI Orchestration
                </h3>
              </div>
            </div>

            <ul className="mt-6 space-y-4">
              {adaptiveSolutions.map((item) => (
                <li key={item} className="flex items-start gap-3 text-sm text-slate-200 sm:text-base">
                  <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-blue-500/20 text-blue-300">
                    <Check className="h-3.5 w-3.5" />
                  </span>
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          </GlassCard>
        </FadeInUp>
      </div>
    </section>
  );
}
