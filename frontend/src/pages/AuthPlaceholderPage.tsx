import { ArrowLeft, ShieldCheck } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import GlassCard from "../components/common/GlassCard";

/**
 * Navigation placeholder for Sign In / Get Started until authentication is implemented.
 */
export default function AuthPlaceholderPage() {
  const [searchParams] = useSearchParams();
  const mode = searchParams.get("mode") === "signin" ? "Sign In" : "Get Started";

  return (
    <main className="flex min-h-screen flex-col items-center justify-center bg-[#050816] bg-grid-pattern px-4">
      <GlassCard className="w-full max-w-md p-8 text-center" hoverGlow={false}>
        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl border border-blue-400/30 bg-blue-500/15 text-blue-300">
          <ShieldCheck className="h-6 w-6" />
        </div>
        <h1 className="mt-5 text-2xl font-bold text-white">{mode}</h1>
        <p className="mt-3 text-sm leading-relaxed text-slate-400">
          Authentication (registration with worldwide timezone detection and
          in-memory JWT login) will be implemented in the upcoming backend and
          auth steps.
        </p>
        <div className="mt-6 flex flex-col gap-3 sm:flex-row sm:justify-center">
          <Link
            to="/"
            className="inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 to-purple-600 px-5 py-2.5 text-sm font-semibold text-white transition hover:from-blue-500 hover:to-purple-500"
          >
            <ArrowLeft className="h-4 w-4" />
            Back to Landing Page
          </Link>
        </div>
      </GlassCard>
    </main>
  );
}
