import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Clock, Globe, Info, LogOut, RefreshCw, ShieldCheck, User } from "lucide-react";
import GlassCard from "../../components/common/GlassCard";
import { ErrorAlert, PageHeader, SuccessBanner } from "../../components/ui/StateFeedback";
import { useAuth } from "../../context/AuthContext";
import { detectBrowserTimezone, formatDateTimeInZone } from "../../utils/datetime";

export default function SettingsPage() {
  const { user, expiresIn, refreshUser, signOut } = useAuth();
  const navigate = useNavigate();
  const browserTimezone = detectBrowserTimezone();

  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const handleRefreshProfile = async () => {
    setRefreshing(true);
    setError(null);
    setSuccessMsg(null);
    try {
      await refreshUser();
      setSuccessMsg("Synchronized profile from GET /api/v1/auth/me.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to refresh profile.");
    } finally {
      setRefreshing(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Account & Scheduling Defaults"
        title="Settings"
        description="Inspect your authenticated profile, stored timezone, scheduling defaults, and in-memory JWT security posture."
        actions={
          <button
            type="button"
            onClick={() => void handleRefreshProfile()}
            disabled={refreshing}
            className="inline-flex items-center gap-2 rounded-xl border border-white/10 bg-white/5 px-3.5 py-2 text-xs font-semibold text-slate-200 hover:bg-white/10 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`} />
            Refresh Profile
          </button>
        }
      />

      {error ? <ErrorAlert message={error} /> : null}
      {successMsg ? (
        <SuccessBanner message={successMsg} onDismiss={() => setSuccessMsg(null)} />
      ) : null}

      <div className="grid gap-6 lg:grid-cols-2">
        {/* User Profile */}
        <GlassCard className="p-6" hoverGlow={false}>
          <h2 className="flex items-center gap-2 text-base font-semibold text-white">
            <User className="h-4 w-4 text-blue-400" />
            Authenticated User Profile
          </h2>
          <p className="mt-1 text-xs text-slate-400">
            Live data returned by <code className="text-slate-300">GET /api/v1/auth/me</code>.
          </p>

          <dl className="mt-4 space-y-3 text-xs">
            <div className="flex justify-between border-b border-white/10 pb-2">
              <dt className="text-slate-400">Full Name</dt>
              <dd className="font-semibold text-white">{user?.name ?? "—"}</dd>
            </div>
            <div className="flex justify-between border-b border-white/10 pb-2">
              <dt className="text-slate-400">Email</dt>
              <dd className="font-medium text-slate-200">{user?.email ?? "—"}</dd>
            </div>
            <div className="flex justify-between border-b border-white/10 pb-2">
              <dt className="text-slate-400">Account Created</dt>
              <dd className="text-slate-200">
                {formatDateTimeInZone(user?.created_at, user?.timezone ?? "UTC")}
              </dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-400">User ID</dt>
              <dd className="font-mono text-[11px] text-slate-400">{user?.id}</dd>
            </div>
          </dl>
        </GlassCard>

        {/* Timezone & Working Hours */}
        <GlassCard className="p-6" hoverGlow={false}>
          <h2 className="flex items-center gap-2 text-base font-semibold text-white">
            <Globe className="h-4 w-4 text-purple-400" />
            Timezone &amp; Working Hours Preferences
          </h2>

          <dl className="mt-4 space-y-3 text-xs">
            <div className="flex justify-between border-b border-white/10 pb-2">
              <dt className="text-slate-400">Saved Account Timezone</dt>
              <dd className="font-semibold text-blue-300">
                {user?.timezone ?? "UTC"}
              </dd>
            </div>
            <div className="flex justify-between border-b border-white/10 pb-2">
              <dt className="text-slate-400">Detected Browser Timezone</dt>
              <dd className="text-slate-200">{browserTimezone}</dd>
            </div>
            <div className="flex justify-between border-b border-white/10 pb-2">
              <dt className="flex items-center gap-1 text-slate-400">
                <Clock className="h-3.5 w-3.5" /> Server Default Working Hours
              </dt>
              <dd className="text-slate-200">09:00 – 21:00 (Local Time)</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-slate-400">Server Focus / Buffer Defaults</dt>
              <dd className="text-slate-200">
                90m max focus · 30m min split · 10m buffer
              </dd>
            </div>
          </dl>

          <div className="mt-4 flex items-start gap-2.5 rounded-xl border border-amber-400/30 bg-amber-500/10 p-3 text-xs text-amber-200">
            <Info className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" />
            <span>
              Your initial IANA timezone is persisted during signup. Editing
              timezone or custom working hours from Settings requires a backend{" "}
              <code className="text-amber-100">UserPreference</code> update endpoint
              (not yet exposed by the FastAPI server).
            </span>
          </div>
        </GlassCard>
      </div>

      {/* Session Security Card */}
      <GlassCard className="flex flex-col gap-4 p-6 sm:flex-row sm:items-center sm:justify-between" hoverGlow={false}>
        <div className="flex items-start gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-emerald-400/30 bg-emerald-500/15 text-emerald-300">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <h3 className="text-sm font-semibold text-white">
              In-Memory JWT Session
            </h3>
            <p className="mt-0.5 text-xs text-slate-400">
              Token TTL: {expiresIn ? `${Math.round(expiresIn / 60)} minutes` : "Active"}.
              Stored strictly in React memory (not <code className="text-slate-300">localStorage</code>).
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={() => {
            signOut("Signed out from Settings.");
            navigate("/auth?mode=signin");
          }}
          className="inline-flex items-center justify-center gap-2 rounded-xl border border-rose-500/35 bg-rose-500/10 px-4 py-2 text-xs font-semibold text-rose-200 hover:bg-rose-500/20"
        >
          <LogOut className="h-3.5 w-3.5" />
          Sign Out
        </button>
      </GlassCard>
    </div>
  );
}
