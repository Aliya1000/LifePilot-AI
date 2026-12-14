import { Link } from "react-router-dom";
import { env } from "../config/env";

export default function SetupStatusPage() {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center bg-[#060b19] px-6">
      <div className="w-full max-w-xl rounded-2xl border border-slate-800 bg-slate-900/70 p-8 backdrop-blur-md">
        <h1 className="text-2xl font-semibold text-white">
          Step 1 Setup Verification
        </h1>
        <p className="mt-2 text-sm text-slate-400">
          Routing and Tailwind CSS styling are working. Backend features,
          authentication, database models, and AI modules will be added in
          upcoming steps.
        </p>
        <div className="mt-5 rounded-lg border border-slate-800 bg-slate-950/70 p-4 text-left text-sm text-slate-300">
          <p>
            <span className="font-medium text-blue-400">Configured API URL:</span>{" "}
            {env.apiBaseUrl}
          </p>
        </div>
        <div className="mt-6">
          <Link
            to="/"
            className="inline-block rounded-lg border border-slate-700 px-4 py-2 text-sm text-slate-200 transition hover:border-blue-500 hover:text-white"
          >
            Back to Home
          </Link>
        </div>
      </div>
    </main>
  );
}
