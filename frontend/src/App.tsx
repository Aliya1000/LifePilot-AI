import { Suspense, lazy } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import ProtectedRoute from "./components/auth/ProtectedRoute";
import DashboardLayout from "./components/layout/DashboardLayout";
import { LoadingState } from "./components/ui/StateFeedback";
import { AuthProvider } from "./context/AuthContext";
import LandingPage from "./pages/LandingPage";

const AuthPage = lazy(() => import("./pages/AuthPage"));
const SetupStatusPage = lazy(() => import("./pages/SetupStatusPage"));
const AnalyticsPage = lazy(() => import("./pages/dashboard/AnalyticsPage"));
const OverviewPage = lazy(() => import("./pages/dashboard/OverviewPage"));
const RecoveryPage = lazy(() => import("./pages/dashboard/RecoveryPage"));
const SchedulePage = lazy(() => import("./pages/dashboard/SchedulePage"));
const SettingsPage = lazy(() => import("./pages/dashboard/SettingsPage"));
const SimulatorPage = lazy(() => import("./pages/dashboard/SimulatorPage"));
const TasksPage = lazy(() => import("./pages/dashboard/TasksPage"));

function RouteFallback() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-[#050816] px-4">
      <div className="w-full max-w-md">
        <LoadingState message="Loading LifePilot workspace..." />
      </div>
    </div>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <Suspense fallback={<RouteFallback />}>
        <Routes>
          <Route path="/" element={<LandingPage />} />
          <Route path="/auth" element={<AuthPage />} />
          <Route path="/setup-status" element={<SetupStatusPage />} />

          <Route
            path="/app"
            element={
              <ProtectedRoute>
                <DashboardLayout />
              </ProtectedRoute>
            }
          >
            <Route index element={<OverviewPage />} />
            <Route path="tasks" element={<TasksPage />} />
            <Route path="schedule" element={<SchedulePage />} />
            <Route path="recovery" element={<RecoveryPage />} />
            <Route path="simulator" element={<SimulatorPage />} />
            <Route path="analytics" element={<AnalyticsPage />} />
            <Route path="settings" element={<SettingsPage />} />
          </Route>

          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
    </AuthProvider>
  );
}
