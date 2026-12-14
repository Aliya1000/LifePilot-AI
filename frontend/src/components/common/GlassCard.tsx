import type { ReactNode } from "react";

interface GlassCardProps {
  children: ReactNode;
  className?: string;
  hoverGlow?: boolean;
}

/**
 * Reusable dark glassmorphism card with subtle border and optional hover glow.
 */
export default function GlassCard({
  children,
  className = "",
  hoverGlow = true,
}: GlassCardProps) {
  return (
    <div
      className={`rounded-2xl border border-white/10 bg-slate-900/50 backdrop-blur-xl shadow-[0_8px_32px_rgba(0,0,0,0.45)] transition-all duration-300 ${
        hoverGlow
          ? "hover:border-blue-400/35 hover:bg-slate-900/70 hover:shadow-[0_0_35px_rgba(59,130,246,0.14)]"
          : ""
      } ${className}`}
    >
      {children}
    </div>
  );
}
