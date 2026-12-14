import { Suspense, lazy } from "react";
import { ArrowRight, Sparkles } from "lucide-react";
import { Link } from "react-router-dom";
import { motion } from "framer-motion";

// Lazy-load the 3D-inspired interactive AI orb so initial text renders immediately
const AiOrbVisual = lazy(() => import("./AiOrbVisual"));

/**
 * Hero section featuring primary value proposition, CTAs, and interactive AI core visual.
 */
export default function HeroSection() {
  return (
    <section className="relative overflow-hidden bg-grid-pattern">
      {/* Ambient radial lighting */}
      <div className="pointer-events-none absolute left-1/2 top-0 -translate-x-1/2 h-[500px] w-[900px] rounded-full bg-gradient-to-b from-blue-600/20 via-purple-600/10 to-transparent blur-3xl" />

      <div className="relative mx-auto grid max-w-7xl items-center gap-12 px-4 pb-20 pt-14 sm:px-6 sm:pt-20 lg:grid-cols-12 lg:gap-8 lg:px-8 lg:py-28">
        {/* Left Copy Column */}
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.6, ease: [0.22, 1, 0.36, 1] }}
          className="text-center lg:col-span-7 lg:text-left"
        >
          <div className="inline-flex items-center gap-2 rounded-full border border-blue-400/30 bg-blue-500/10 px-4 py-1.5 text-xs font-semibold text-blue-300 backdrop-blur-md">
            <Sparkles className="h-3.5 w-3.5 text-purple-400" />
            <span>Your day changes. Your AI adapts.</span>
          </div>

          <h1 className="mt-6 text-4xl font-extrabold tracking-tight text-white sm:text-5xl lg:text-6xl lg:leading-[1.08]">
            Your Life,{" "}
            <span className="bg-gradient-to-r from-blue-400 via-sky-300 to-purple-400 bg-clip-text text-transparent">
              Intelligently Orchestrated.
            </span>
          </h1>

          <p className="mx-auto mt-6 max-w-2xl text-base leading-relaxed text-slate-300 sm:text-lg lg:mx-0">
            LifePilot AI turns plain-English tasks into realistic, conflict-free
            daily schedules. When delays or interruptions hit, it proposes calm
            recovery plans and lets you simulate What-If scenarios—never
            modifying your calendar without your approval.
          </p>

          <div className="mt-8 flex flex-col items-center justify-center gap-4 sm:flex-row lg:justify-start">
            <Link
              to="/auth?mode=signup"
              className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 to-purple-600 px-6 py-3.5 text-sm font-semibold text-white shadow-[0_0_28px_rgba(59,130,246,0.4)] transition hover:from-blue-500 hover:to-purple-500 hover:shadow-[0_0_36px_rgba(139,92,246,0.55)] sm:w-auto"
            >
              Get Started
              <ArrowRight className="h-4 w-4" />
            </Link>

            <a
              href="#features"
              className="inline-flex w-full items-center justify-center rounded-xl border border-white/15 bg-white/5 px-6 py-3.5 text-sm font-semibold text-slate-200 backdrop-blur-md transition hover:border-blue-400/40 hover:bg-white/10 sm:w-auto"
            >
              Explore Features
            </a>
          </div>

          {/* Key Guarantees Strip */}
          <div className="mt-10 flex flex-wrap items-center justify-center gap-x-6 gap-y-2 text-xs text-slate-400 lg:justify-start">
            <span className="flex items-center gap-2">
              <span className="h-1.5 w-1.5 rounded-full bg-blue-400" />
              Zero-overlap deterministic engine
            </span>
            <span className="flex items-center gap-2">
              <span className="h-1.5 w-1.5 rounded-full bg-purple-400" />
              Approval-first schedule changes
            </span>
            <span className="flex items-center gap-2">
              <span className="h-1.5 w-1.5 rounded-full bg-sky-400" />
              Worldwide timezone support
            </span>
          </div>
        </motion.div>

        {/* Right Lazy-Loaded 3D-Inspired Visual Column */}
        <motion.div
          initial={{ opacity: 0, scale: 0.94 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ duration: 0.7, delay: 0.1, ease: [0.22, 1, 0.36, 1] }}
          className="lg:col-span-5"
        >
          <Suspense
            fallback={
              <div className="mx-auto flex h-[340px] w-full max-w-[440px] items-center justify-center sm:h-[420px]">
                <div className="h-40 w-40 animate-pulse rounded-full bg-blue-500/20 blur-xl" />
              </div>
            }
          >
            <AiOrbVisual />
          </Suspense>
        </motion.div>
      </div>
    </section>
  );
}
