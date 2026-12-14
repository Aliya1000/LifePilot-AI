import { Link } from "react-router-dom";

/**
 * Clean SaaS footer reinforcing brand identity and product navigation.
 */
export default function Footer() {
  return (
    <footer className="border-t border-white/10 bg-[#040713]">
      <div className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8">
        <div className="flex flex-col justify-between gap-8 md:flex-row md:items-center">
          <div>
            <Link to="/" className="font-display text-lg font-bold text-white">
              LifePilot{" "}
              <span className="bg-gradient-to-r from-blue-400 to-purple-400 bg-clip-text text-transparent">
                AI
              </span>
            </Link>
            <p className="mt-2 text-sm text-slate-400">
              Your day changes. Your AI adapts.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-6 text-sm text-slate-400">
            <a href="#problem-solution" className="transition hover:text-white">
              Why Adaptive AI
            </a>
            <a href="#features" className="transition hover:text-white">
              Features
            </a>
            <a href="#how-it-works" className="transition hover:text-white">
              How It Works
            </a>
            <Link to="/setup-status" className="transition hover:text-white">
              System Status
            </Link>
            <Link to="/auth?mode=signin" className="transition hover:text-white">
              Sign In
            </Link>
          </div>
        </div>

        <div className="mt-8 flex flex-col items-start justify-between gap-3 border-t border-white/10 pt-6 text-xs text-slate-500 sm:flex-row sm:items-center">
          <p>© {new Date().getFullYear()} LifePilot AI. All rights reserved.</p>
          <p>Human-in-the-loop adaptive scheduling • Zero silent changes</p>
        </div>
      </div>
    </footer>
  );
}
