import { useState } from "react";
import { NavLink, Link, Outlet, useNavigate } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import {
  BarChart3,
  CalendarClock,
  CheckSquare,
  FlaskConical,
  Globe,
  LayoutDashboard,
  LifeBuoy,
  LogOut,
  Menu,
  Settings,
  X,
} from "lucide-react";
import { useAuth } from "../../context/AuthContext";

const NAV_ITEMS = [
  { to: "/app", label: "Overview", icon: LayoutDashboard, end: true },
  { to: "/app/tasks", label: "Tasks & AI", icon: CheckSquare, end: false },
  { to: "/app/schedule", label: "Adaptive Schedule", icon: CalendarClock, end: false },
  { to: "/app/recovery", label: "Recovery Center", icon: LifeBuoy, end: false },
  { to: "/app/simulator", label: "What-If Simulator", icon: FlaskConical, end: false },
  { to: "/app/analytics", label: "Analytics", icon: BarChart3, end: false },
  { to: "/app/settings", label: "Settings", icon: Settings, end: false },
] as const;

/**
 * Authenticated SaaS workspace shell with responsive sidebar and mobile drawer.
 */
export default function DashboardLayout() {
  const { user, signOut } = useAuth();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);

  const handleSignOut = () => {
    signOut("Signed out cleanly.");
    navigate("/auth?mode=signin");
  };

  const SidebarContent = (
    <div className="flex h-full flex-col justify-between">
      <div>
        <div className="flex items-center justify-between px-4 py-5">
          <Link to="/" className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-blue-400/35 bg-gradient-to-br from-blue-500/20 to-purple-600/25 shadow-[0_0_20px_rgba(59,130,246,0.28)]">
              <svg viewBox="0 0 24 24" fill="none" className="h-5 w-5 text-blue-300" aria-hidden="true">
                <circle cx="12" cy="12" r="8.5" stroke="currentColor" strokeWidth="1.5" strokeDasharray="4 3" />
                <path d="M12 5.5L14.8 12L12 18.5L9.2 12L12 5.5Z" fill="url(#lp-dash-grad)" />
                <defs>
                  <linearGradient id="lp-dash-grad" x1="9" y1="5" x2="15" y2="19" gradientUnits="userSpaceOnUse">
                    <stop stopColor="#60A5FA" />
                    <stop offset="1" stopColor="#C084FC" />
                  </linearGradient>
                </defs>
              </svg>
            </div>
            <span className="font-display text-lg font-bold tracking-tight text-white">
              LifePilot{" "}
              <span className="bg-gradient-to-r from-blue-400 to-purple-400 bg-clip-text text-transparent">
                AI
              </span>
            </span>
          </Link>

          <button
            type="button"
            onClick={() => setMobileOpen(false)}
            aria-label="Close navigation drawer"
            className="rounded-lg border border-white/10 p-1.5 text-slate-300 hover:bg-white/10 lg:hidden"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <nav className="mt-2 space-y-1 px-3" aria-label="Dashboard Navigation">
          {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              onClick={() => setMobileOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition ${
                  isActive
                    ? "border border-blue-400/35 bg-gradient-to-r from-blue-500/20 to-purple-500/15 text-white shadow-[0_0_20px_rgba(59,130,246,0.16)]"
                    : "border border-transparent text-slate-400 hover:bg-white/5 hover:text-slate-100"
                }`
              }
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>
      </div>

      <div className="border-t border-white/10 p-4">
        <div className="rounded-xl border border-white/10 bg-slate-900/60 p-3">
          <p className="truncate text-sm font-semibold text-white">
            {user?.name ?? "User"}
          </p>
          <p className="truncate text-xs text-slate-400">{user?.email}</p>
          <div className="mt-2 inline-flex items-center gap-1.5 rounded-full border border-blue-400/25 bg-blue-500/10 px-2.5 py-0.5 text-[11px] font-medium text-blue-200">
            <Globe className="h-3 w-3" />
            <span>{user?.timezone ?? "UTC"}</span>
          </div>
        </div>

        <button
          type="button"
          onClick={handleSignOut}
          className="mt-3 flex w-full items-center justify-center gap-2 rounded-xl border border-white/10 bg-white/5 px-3 py-2 text-xs font-semibold text-slate-300 transition hover:border-rose-400/35 hover:bg-rose-500/10 hover:text-rose-200"
        >
          <LogOut className="h-3.5 w-3.5" />
          Sign Out
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-[#050816] text-slate-100">
      {/* Desktop Fixed Sidebar */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 border-r border-white/10 bg-[#070c1f]/95 backdrop-blur-xl lg:block">
        {SidebarContent}
      </aside>

      {/* Mobile Drawer */}
      <AnimatePresence>
        {mobileOpen ? (
          <>
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={() => setMobileOpen(false)}
              className="fixed inset-0 z-40 bg-black/70 backdrop-blur-sm lg:hidden"
            />
            <motion.aside
              initial={{ x: -272 }}
              animate={{ x: 0 }}
              exit={{ x: -272 }}
              transition={{ duration: 0.2 }}
              className="fixed inset-y-0 left-0 z-50 w-64 border-r border-white/10 bg-[#070c1f] lg:hidden"
            >
              {SidebarContent}
            </motion.aside>
          </>
        ) : null}
      </AnimatePresence>

      {/* Main Content Area */}
      <div className="flex min-h-screen flex-col lg:pl-64">
        <header className="sticky top-0 z-20 flex items-center justify-between border-b border-white/10 bg-[#050816]/80 px-4 py-3 backdrop-blur-xl sm:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation menu"
              className="rounded-lg border border-white/10 bg-white/5 p-2 text-slate-200 hover:bg-white/10 lg:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>
            <span className="text-xs font-medium text-slate-400">
              Adaptive Workspace · Approval-first scheduling active
            </span>
          </div>

          <div className="flex items-center gap-2.5 text-xs text-slate-300">
            <span className="hidden rounded-full border border-white/10 bg-white/5 px-3 py-1 sm:inline-flex sm:items-center sm:gap-1.5">
              <Globe className="h-3.5 w-3.5 text-blue-400" />
              {user?.timezone ?? "UTC"}
            </span>
          </div>
        </header>

        <main className="flex-1 bg-grid-pattern px-4 py-6 sm:px-6 lg:px-8">
          <div className="mx-auto max-w-7xl">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}
