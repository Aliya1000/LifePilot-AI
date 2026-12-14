import {
  Activity,
  CalendarClock,
  FlaskConical,
  MessageSquareText,
  RefreshCcw,
} from "lucide-react";
import type { ComponentType } from "react";
import GlassCard from "../common/GlassCard";
import { FadeInUp } from "../common/MotionPrimitives";
import SectionHeader from "../common/SectionHeader";

interface FeatureItem {
  title: string;
  description: string;
  badge: string;
  icon: ComponentType<{ className?: string }>;
  accent: string;
  span?: string;
}

const features: FeatureItem[] = [
  {
    title: "Natural Language Task Understanding",
    description:
      "Type responsibilities the way you think—\"Finish OS lab by Friday 5 PM, takes 2 hours, high priority\". LifePilot extracts structured tasks, durations, and deadlines automatically.",
    badge: "AI Extraction",
    icon: MessageSquareText,
    accent: "text-blue-400 bg-blue-500/15 border-blue-400/25",
    span: "lg:col-span-2",
  },
  {
    title: "Adaptive Daily Planner",
    description:
      "Builds conflict-free schedules around your working hours, locked classes or meetings, and personal buffer rules—flagging deadline risks clearly.",
    badge: "Deterministic Engine",
    icon: CalendarClock,
    accent: "text-purple-400 bg-purple-500/15 border-purple-400/25",
  },
  {
    title: "Dynamic Recovery Engine",
    description:
      "Running late or interrupted? Generate alternative recovery proposals with clear before-and-after comparisons. Nothing changes until you approve.",
    badge: "Human-in-the-Loop",
    icon: RefreshCcw,
    accent: "text-sky-400 bg-sky-500/15 border-sky-400/25",
  },
  {
    title: "What-If Schedule Simulator",
    description:
      "Test hypothetical commitments or reduced hours in a safe zero-write sandbox to see displaced tasks and deadline impact before saying yes.",
    badge: "Safe Sandbox",
    icon: FlaskConical,
    accent: "text-indigo-400 bg-indigo-500/15 border-indigo-400/25",
  },
  {
    title: "Personal Productivity Intelligence",
    description:
      "Learns from your actual task completion history—tracking estimation accuracy, peak focus windows, and common delay patterns over time.",
    badge: "Real History",
    icon: Activity,
    accent: "text-violet-400 bg-violet-500/15 border-violet-400/25",
  },
];

/**
 * Showcases LifePilot AI's five core product capabilities in a responsive bento grid.
 */
export default function FeaturesSection() {
  return (
    <section
      id="features"
      className="relative mx-auto max-w-7xl px-4 py-20 sm:px-6 lg:px-8 lg:py-28"
    >
      <FadeInUp>
        <SectionHeader
          badge="Core Capabilities"
          title="Everything you need to plan,"
          highlight="recover, and stay ahead."
          subtitle="Built with deterministic scheduling safety and AI comprehension—designed for students, engineers, freelancers, and busy professionals."
        />
      </FadeInUp>

      <div className="mt-14 grid gap-6 md:grid-cols-2 lg:grid-cols-3">
        {features.map((feature, index) => {
          const Icon = feature.icon;
          return (
            <FadeInUp
              key={feature.title}
              delay={index * 0.06}
              className={feature.span ?? ""}
            >
              <GlassCard className="flex h-full flex-col justify-between p-7">
                <div>
                  <div className="flex items-center justify-between gap-4">
                    <div
                      className={`flex h-11 w-11 items-center justify-center rounded-xl border ${feature.accent}`}
                    >
                      <Icon className="h-5 w-5" />
                    </div>
                    <span className="rounded-full border border-white/10 bg-white/5 px-3 py-1 text-[11px] font-medium text-slate-300">
                      {feature.badge}
                    </span>
                  </div>
                  <h3 className="mt-5 text-xl font-bold text-white">
                    {feature.title}
                  </h3>
                  <p className="mt-2.5 text-sm leading-relaxed text-slate-400 sm:text-base">
                    {feature.description}
                  </p>
                </div>
              </GlassCard>
            </FadeInUp>
          );
        })}
      </div>
    </section>
  );
}
