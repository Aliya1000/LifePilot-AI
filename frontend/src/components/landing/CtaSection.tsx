import { ArrowRight } from "lucide-react";
import { Link } from "react-router-dom";
import { FadeInUp } from "../common/MotionPrimitives";

/**
 * Final call-to-action banner inviting users to start using LifePilot AI.
 */
export default function CtaSection() {
  return (
    <section className="mx-auto max-w-7xl px-4 pb-24 pt-10 sm:px-6 lg:px-8">
      <FadeInUp>
        <div className="relative overflow-hidden rounded-3xl border border-blue-400/25 bg-gradient-to-br from-blue-950/60 via-slate-900/80 to-purple-950/60 px-6 py-14 text-center shadow-[0_0_60px_rgba(59,130,246,0.16)] backdrop-blur-xl sm:px-12 sm:py-20">
          <div className="pointer-events-none absolute -left-24 -top-24 h-64 w-64 rounded-full bg-blue-500/20 blur-3xl" />
          <div className="pointer-events-none absolute -bottom-24 -right-24 h-64 w-64 rounded-full bg-purple-600/20 blur-3xl" />

          <p className="text-xs font-semibold uppercase tracking-widest text-blue-300">
            Your day changes. Your AI adapts.
          </p>
          <h2 className="mx-auto mt-3 max-w-2xl text-3xl font-bold tracking-tight text-white sm:text-4xl">
            Ready to take back control of your schedule?
          </h2>
          <p className="mx-auto mt-4 max-w-xl text-base text-slate-300">
            Plan realistically, recover gracefully from interruptions, and test
            every commitment before it hits your calendar.
          </p>

          <div className="mt-8 flex flex-col items-center justify-center gap-4 sm:flex-row">
            <Link
              to="/auth?mode=signup"
              className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 to-purple-600 px-6 py-3 text-sm font-semibold text-white shadow-[0_0_30px_rgba(59,130,246,0.4)] transition hover:from-blue-500 hover:to-purple-500"
            >
              Get Started
              <ArrowRight className="h-4 w-4" />
            </Link>
            <a
              href="#features"
              className="inline-flex items-center rounded-xl border border-white/15 bg-white/5 px-6 py-3 text-sm font-semibold text-slate-200 transition hover:border-blue-400/40 hover:bg-white/10"
            >
              Explore Features
            </a>
          </div>
        </div>
      </FadeInUp>
    </section>
  );
}
