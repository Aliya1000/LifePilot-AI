import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import App from "../App";
import ProtectedRoute from "../components/auth/ProtectedRoute";
import { AuthProvider } from "../context/AuthContext";
import { Route, Routes } from "react-router-dom";

describe("Authentication and ProtectedRoute", () => {
  it("redirects unauthenticated visitors from /app to /auth sign-in", async () => {
    window.history.pushState({}, "", "/app");
    render(
      <MemoryRouter initialEntries={["/app"]}>
        <AuthProvider>
          <Routes>
            <Route path="/auth" element={<div>Sign In Gate</div>} />
            <Route
              path="/app"
              element={
                <ProtectedRoute>
                  <div>Secret Dashboard</div>
                </ProtectedRoute>
              }
            />
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    );

    expect(await screen.findByText("Sign In Gate")).toBeInTheDocument();
    expect(screen.queryByText("Secret Dashboard")).not.toBeInTheDocument();
  });

  it("signs in via /auth, renders dashboard overview, and clears session on Sign Out", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/login")) {
        return new Response(
          JSON.stringify({
            access_token: "jwt-test-token",
            token_type: "bearer",
            expires_in: 1800,
            user: {
              id: "11111111-1111-1111-1111-111111111111",
              name: "Riya",
              email: "riya@example.com",
              timezone: "Asia/Kolkata",
              created_at: "2026-12-14T10:00:00Z",
            },
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.includes("/api/v1/analytics/overview")) {
        return new Response(
          JSON.stringify({
            timezone: "Asia/Kolkata",
            start_date: "2026-11-15",
            end_date: "2026-12-14",
            generated_at_utc: "2026-12-14T10:00:00Z",
            completed_tasks_count: 0,
            eligible_tasks_count: 0,
            task_completion_rate: {
              value: null,
              available: false,
              numerator: 0,
              denominator: 0,
              unavailable_reason: "No eligible tasks yet.",
            },
            focus_execution_rate: {
              value: null,
              available: false,
              numerator: 0,
              denominator: 0,
              unavailable_reason: "No planned blocks yet.",
            },
            completed_focus_minutes: 0,
            planned_vs_actual: {
              status: "UNAVAILABLE",
              reliable_task_count: 0,
              total_evaluated_tasks: 0,
              planned_task_estimated_minutes: 0,
              planned_schedule_block_minutes: 0,
              completed_block_minutes: 0,
              actual_logged_minutes: null,
              variance_minutes: null,
              estimation_accuracy_percent: null,
              limitation_note: "No actual logs yet.",
            },
            delayed_tasks_count: 0,
            overdue_tasks_count: 0,
            frequently_postponed_count: 0,
            current_streak_days: 0,
            top_insights: [],
            top_recommendations: [],
            data_limitations: ["No actual logs yet."],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.includes("/api/v1/schedule/blocks")) {
        return new Response(JSON.stringify([]), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      if (url.includes("/api/v1/tasks")) {
        return new Response(
          JSON.stringify({ items: [], total: 0, limit: 100, offset: 0 }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      return new Response(JSON.stringify({ detail: "Not found" }), {
        status: 404,
        headers: { "Content-Type": "application/json" },
      });
    });
    vi.stubGlobal("fetch", fetchMock);

    window.history.pushState({}, "", "/auth?mode=signin");
    render(
      <MemoryRouter initialEntries={["/auth?mode=signin"]}>
        <App />
      </MemoryRouter>
    );

    await user.type(await screen.findByPlaceholderText("you@example.com"), "riya@example.com");
    await user.type(screen.getByPlaceholderText("Enter your password"), "StrongPass123!");
    await user.click(screen.getByRole("button", { name: "Sign In" }));

    expect(
      await screen.findByText(/Welcome back, Riya/i)
    ).toBeInTheDocument();
    expect((await screen.findAllByText("Unavailable")).length).toBeGreaterThanOrEqual(1);
    expect(
      await screen.findByText(/No blocks committed for today/i)
    ).toBeInTheDocument();

    // Sign Out protects routes again
    await user.click(screen.getByRole("button", { name: /Sign Out/i }));
    await waitFor(() => {
      expect(screen.getByText(/Sign In to LifePilot AI/i)).toBeInTheDocument();
    });
  });
});
