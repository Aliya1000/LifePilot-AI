import GlassCard from "../common/GlassCard";
import { FadeInUp } from "../common/MotionPrimitives";
import SectionHeader from "../common/SectionHeader";

interface WorkflowStep {
  number: string;
  title: string;
  description: string;
}

const steps: WorkflowStep[] = [
  {
    number: "01",
    title: "Capture your tasks",
    description:
      "Write tasks naturally in plain English. LifePilot extracts titles, deadlines, estimated effort, and priorities for your review.",
  },
  {
    number: "02",
    title: "Generate a realistic plan",
    description:
      "Our deterministic scheduler fits tasks around locked events and buffer rules—never overlapping blocks or hiding deadline risks.",
  },
  {
    number: "03",
    title: "Adapt when your day changes",
    description:
      "Got delayed or interrupted? Compare alternative recovery proposals side-by-side and approve the revision that works for you.",
  },
  {
    number: "04",
    title: "Learn from your productivity patterns",
    description:
      "Track real execution against estimates to uncover peak focus hours and continually sharpen future planning.",
  },
];

/**
 * Four-step workflow explaining how LifePilot AI works end-to-end.
 */
export default function HowItWorksSection() {
  return (
    <section
      id="how-it-works"
      className="relative mx-auto max-w-7xl px-4 py-20 sm:px-6 lg:px-8 lg:py-28"
    >
      <FadeInUp>
        <SectionHeader
          badge="How It Works"
          title="From messy thoughts to a"
          highlight="resilient daily plan."
          subtitle="A transparent four-step loop that adapts with you while keeping you in command of every schedule change."
        />
      </FadeInUp>

      <div className="mt-14 grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
        {steps.map((step, index) => (
          <FadeInUp key={step.number} delay={index * 0.08}>
            <GlassCard className="relative h-full p-6 sm:p-7">
              <div className="flex items-center justify-between">
                <span className="font-display text-3xl font-extrabold bg-gradient-to-r from-blue-400 to-purple-400 bg-clip-text text-transparent">
                  {step.number}
                </span>
                <span className="h-px flex-1 ml-4 bg-gradient-to-r from-blue-500/40 to-transparent" />
              </div>
              <h3 className="mt-5 text-lg font-bold text-white">{step.title}</h3>
              <p className="mt-2.5 text-sm leading-relaxed text-slate-400">
                {step.description}
              </p>
            </GlassCard>
          </FadeInUp>
        ))}
      </div>
    </section>
  );
}
