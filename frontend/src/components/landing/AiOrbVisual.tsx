import { motion, useMotionValue, useSpring, useTransform } from "framer-motion";
import { CheckCircle2, ShieldCheck, Sparkles } from "lucide-react";
import type { MouseEvent } from "react";

/**
 * Interactive 3D-inspired glowing AI core visual for the Hero section.
 * Lazy-loaded from LandingPage to keep initial route paint fast.
 */
export default function AiOrbVisual() {
  const mouseX = useMotionValue(0);
  const mouseY = useMotionValue(0);

  const rotateX = useSpring(useTransform(mouseY, [-150, 150], [14, -14]), {
    stiffness: 140,
    damping: 20,
  });
  const rotateY = useSpring(useTransform(mouseX, [-150, 150], [-14, 14]), {
    stiffness: 140,
    damping: 20,
  });

  function handleMouseMove(event: MouseEvent<HTMLDivElement>) {
    const rect = event.currentTarget.getBoundingClientRect();
    const x = event.clientX - rect.left - rect.width / 2;
    const y = event.clientY - rect.top - rect.height / 2;
    mouseX.set(x);
    mouseY.set(y);
  }

  function handleMouseLeave() {
    mouseX.set(0);
    mouseY.set(0);
  }

  return (
    <div
      onMouseMove={handleMouseMove}
      onMouseLeave={handleMouseLeave}
      className="perspective-1000 relative mx-auto flex h-[340px] w-full max-w-[440px] items-center justify-center sm:h-[420px]"
    >
      {/* Ambient background glow */}
      <div className="pointer-events-none absolute h-72 w-72 rounded-full bg-gradient-to-tr from-blue-600/30 via-indigo-500/20 to-purple-600/30 blur-3xl" />

      {/* Mouse-reactive 3D stage */}
      <motion.div
        style={{ rotateX, rotateY }}
        className="preserve-3d relative flex h-72 w-72 items-center justify-center sm:h-80 sm:w-80"
      >
        {/* Outer rotating orbital ring */}
        <motion.div
          animate={{ rotate: 360 }}
          transition={{ duration: 22, repeat: Infinity, ease: "linear" }}
          className="absolute inset-0 rounded-full border border-blue-400/25 shadow-[0_0_30px_rgba(59,130,246,0.16)]"
        >
          <span className="absolute -top-1.5 left-1/2 h-3 w-3 -translate-x-1/2 rounded-full bg-blue-400 shadow-[0_0_12px_#60a5fa]" />
        </motion.div>

        {/* Middle tilted orbital ring */}
        <motion.div
          animate={{ rotate: -360 }}
          transition={{ duration: 16, repeat: Infinity, ease: "linear" }}
          className="absolute inset-6 rounded-full border border-dashed border-purple-400/35"
        >
          <span className="absolute -bottom-1.5 left-1/2 h-2.5 w-2.5 -translate-x-1/2 rounded-full bg-purple-400 shadow-[0_0_12px_#c084fc]" />
        </motion.div>

        {/* Inner pulse halo */}
        <motion.div
          animate={{ scale: [1, 1.07, 1], opacity: [0.55, 0.85, 0.55] }}
          transition={{ duration: 4, repeat: Infinity, ease: "easeInOut" }}
          className="absolute inset-14 rounded-full bg-gradient-to-br from-blue-500/30 to-purple-600/30 blur-xl"
        />

        {/* Core glowing sphere */}
        <motion.div
          animate={{ y: [-4, 4, -4] }}
          transition={{ duration: 5, repeat: Infinity, ease: "easeInOut" }}
          className="relative flex h-36 w-36 flex-col items-center justify-center rounded-full border border-white/25 bg-[radial-gradient(circle_at_30%_30%,#60a5fa_0%,#3b82f6_30%,#6d28d9_70%,#0f172a_100%)] shadow-[0_0_60px_rgba(96,165,250,0.45),inset_0_0_24px_rgba(255,255,255,0.25)] sm:h-40 sm:w-40"
        >
          <Sparkles className="h-7 w-7 text-white/90 drop-shadow" />
          <span className="mt-1 text-[11px] font-semibold uppercase tracking-widest text-blue-100/90">
            Adaptive Core
          </span>
        </motion.div>

        {/* Floating Glassmorphic Status Pills */}
        <motion.div
          animate={{ y: [-5, 5, -5] }}
          transition={{ duration: 4.5, repeat: Infinity, ease: "easeInOut" }}
          className="absolute -left-4 top-6 flex items-center gap-2 rounded-xl border border-blue-400/30 bg-slate-900/85 px-3 py-2 text-xs text-slate-100 shadow-xl backdrop-blur-md sm:-left-10"
        >
          <ShieldCheck className="h-4 w-4 text-blue-400" />
          <span>0 Schedule Overlaps</span>
        </motion.div>

        <motion.div
          animate={{ y: [5, -5, 5] }}
          transition={{ duration: 5.2, repeat: Infinity, ease: "easeInOut" }}
          className="absolute -right-4 bottom-8 flex items-center gap-2 rounded-xl border border-purple-400/30 bg-slate-900/85 px-3 py-2 text-xs text-slate-100 shadow-xl backdrop-blur-md sm:-right-10"
        >
          <CheckCircle2 className="h-4 w-4 text-purple-400" />
          <span>Proposal Ready • Approve?</span>
        </motion.div>
      </motion.div>
    </div>
  );
}
