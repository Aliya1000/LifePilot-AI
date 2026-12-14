import { useEffect, useState, type FormEvent } from "react";
import { ArrowLeft, Globe, Lock, ShieldCheck, UserPlus } from "lucide-react";
import {
  Link,
  Navigate,
  useLocation,
  useNavigate,
  useSearchParams,
} from "react-router-dom";
import GlassCard from "../components/common/GlassCard";
import { ErrorAlert } from "../components/ui/StateFeedback";
import { useAuth } from "../context/AuthContext";
import { detectBrowserTimezone } from "../utils/datetime";

export default function AuthPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const mode = searchParams.get("mode") === "signup" ? "signup" : "signin";
  const { isAuthenticated, signIn, signUp, sessionNotice, clearSessionNotice } =
    useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const redirectTarget =
    (location.state as { from?: string } | null)?.from || "/app";

  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [timezone, setTimezone] = useState<string>(() => detectBrowserTimezone());
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setError(null);
  }, [mode]);

  if (isAuthenticated) {
    return <Navigate to={redirectTarget} replace />;
  }

  const switchMode = (nextMode: "signin" | "signup") => {
    clearSessionNotice();
    setError(null);
    setSearchParams({ mode: nextMode });
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    clearSessionNotice();
    setSubmitting(true);
    try {
      if (mode === "signin") {
        await signIn({ email: email.trim(), password });
      } else {
        await signUp({
          name: name.trim(),
          email: email.trim(),
          password,
          timezone: timezone.trim() || "UTC",
        });
      }
      navigate(redirectTarget, { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="relative flex min-h-screen flex-col items-center justify-center bg-[#050816] bg-grid-pattern px-4 py-10">
      <div className="pointer-events-none absolute left-1/2 top-0 h-80 w-[640px] -translate-x-1/2 rounded-full bg-gradient-to-b from-blue-600/20 via-purple-600/10 to-transparent blur-3xl" />

      <div className="relative w-full max-w-md">
        <Link
          to="/"
          className="mb-4 inline-flex items-center gap-2 text-xs font-medium text-slate-400 transition hover:text-white"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Landing Page
        </Link>

        <GlassCard className="p-6 sm:p-8" hoverGlow={false}>
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl border border-blue-400/35 bg-gradient-to-br from-blue-500/20 to-purple-500/20 text-blue-300">
              {mode === "signin" ? (
                <Lock className="h-5 w-5" />
              ) : (
                <UserPlus className="h-5 w-5" />
              )}
            </div>
            <div>
              <h1 className="text-xl font-bold text-white">
                {mode === "signin" ? "Sign In to LifePilot AI" : "Create Your Account"}
              </h1>
              <p className="text-xs text-slate-400">
                {mode === "signin"
                  ? "Access your tasks, adaptive schedule, and analytics."
                  : "Worldwide timezone detection with UTC persistence."}
              </p>
            </div>
          </div>

          {/* Tabs */}
          <div
            role="tablist"
            aria-label="Authentication mode"
            className="mt-6 grid grid-cols-2 rounded-xl border border-white/10 bg-slate-950/60 p-1 text-xs font-semibold"
          >
            <button
              type="button"
              role="tab"
              aria-selected={mode === "signin"}
              onClick={() => switchMode("signin")}
              className={`rounded-lg py-2 transition ${
                mode === "signin"
                  ? "bg-gradient-to-r from-blue-600 to-purple-600 text-white shadow"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={mode === "signup"}
              onClick={() => switchMode("signup")}
              className={`rounded-lg py-2 transition ${
                mode === "signup"
                  ? "bg-gradient-to-r from-blue-600 to-purple-600 text-white shadow"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              Get Started
            </button>
          </div>

          {sessionNotice ? (
            <div className="mt-4 rounded-xl border border-amber-400/35 bg-amber-500/10 p-3 text-xs text-amber-200">
              {sessionNotice}
            </div>
          ) : null}

          {error ? (
            <div className="mt-4">
              <ErrorAlert message={error} />
            </div>
          ) : null}

          <form onSubmit={handleSubmit} className="mt-5 space-y-4">
            {mode === "signup" ? (
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-300">
                  Full Name
                </label>
                <input
                  type="text"
                  required
                  minLength={2}
                  maxLength={120}
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Alex Sharma"
                  className="w-full rounded-xl border border-white/10 bg-slate-950/70 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 outline-none focus:border-blue-400"
                />
              </div>
            ) : null}

            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">
                Email Address
              </label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                className="w-full rounded-xl border border-white/10 bg-slate-950/70 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 outline-none focus:border-blue-400"
              />
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">
                Password
              </label>
              <input
                type="password"
                required
                minLength={mode === "signup" ? 8 : 1}
                maxLength={128}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder={mode === "signup" ? "Minimum 8 characters" : "Enter your password"}
                className="w-full rounded-xl border border-white/10 bg-slate-950/70 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 outline-none focus:border-blue-400"
              />
            </div>

            {mode === "signup" ? (
              <div>
                <label className="mb-1.5 flex items-center justify-between text-xs font-medium text-slate-300">
                  <span>IANA Timezone</span>
                  <button
                    type="button"
                    onClick={() => setTimezone(detectBrowserTimezone())}
                    className="inline-flex items-center gap-1 text-[11px] text-blue-400 hover:text-blue-300"
                  >
                    <Globe className="h-3 w-3" />
                    Detect browser zone
                  </button>
                </label>
                <input
                  type="text"
                  required
                  value={timezone}
                  onChange={(e) => setTimezone(e.target.value)}
                  placeholder="America/New_York"
                  className="w-full rounded-xl border border-white/10 bg-slate-950/70 px-3.5 py-2.5 text-sm text-white placeholder-slate-500 outline-none focus:border-blue-400"
                />
              </div>
            ) : null}

            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded-xl bg-gradient-to-r from-blue-600 to-purple-600 py-3 text-sm font-semibold text-white shadow-[0_0_24px_rgba(59,130,246,0.35)] transition hover:from-blue-500 hover:to-purple-500 disabled:opacity-50"
            >
              {submitting
                ? mode === "signin"
                  ? "Signing in..."
                  : "Creating account..."
                : mode === "signin"
                ? "Sign In"
                : "Create Account"}
            </button>
          </form>

          <div className="mt-5 flex items-start gap-2 rounded-xl border border-white/10 bg-slate-950/50 p-3 text-[11px] leading-relaxed text-slate-400">
            <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-blue-400" />
            <span>
              Security policy: Your short-lived JWT access token is held strictly
              in frontend memory (never saved to browser storage).
            </span>
          </div>
        </GlassCard>
      </div>
    </main>
  );
}
