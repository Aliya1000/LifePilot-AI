import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import ProposalCard from "../components/schedule/ProposalCard";
import AnalyticsPage from "../pages/dashboard/AnalyticsPage";
import TasksPage from "../pages/dashboard/TasksPage";
import { AuthProvider } from "../context/AuthContext";
import type { ScheduleProposalResponse } from "../types/api";

function renderWithProviders(ui: React.ReactElement) {
  return render(
    <MemoryRouter>
      <AuthProvider>{ui}</AuthProvider>
    </MemoryRouter>
  );
}

describe("Dashboard critical actions and error/empty/loading states", () => {
  it("shows loading and empty states on TasksPage and requires confirmation to save AI draft", async () => {
    const user = userEvent.setup();
    const savedTasks: unknown[] = [];

    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = init?.method ?? "GET";

      if (url.includes("/api/v1/tasks/extract") && method === "POST") {
        return new Response(
          JSON.stringify({
            draft: {
              title: "Prepare OS Presentation",
              description: "Draft slides for OS seminar",
              deadline: "2026-12-16T12:00:00Z",
              estimated_duration_minutes: 60,
              priority: "HIGH",
              splittable: true,
              raw_input: "Prepare OS Presentation by Dec 16 high priority",
            },
            missing_fields: ["estimated_duration_minutes"],
            assumed_fields: ["estimated_duration_minutes"],
            invalid_fields: [],
            warnings: ["Duration defaulted to 60 minutes (assumed). Review before saving."],
            requires_user_correction: false,
            confidence: 0.91,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }

      if (url.endsWith("/api/v1/tasks") && method === "POST") {
        const body = JSON.parse(String(init?.body)) as Record<string, unknown>;
        const created = {
          id: "22222222-2222-2222-2222-222222222222",
          user_id: "11111111-1111-1111-1111-111111111111",
          title: body.title,
          description: body.description ?? null,
          deadline: body.deadline ?? null,
          estimated_duration_minutes: body.estimated_duration_minutes,
          remaining_duration_minutes: body.estimated_duration_minutes,
          priority: body.priority ?? "MEDIUM",
          status: "TODO",
          splittable: body.splittable ?? true,
          raw_input: body.raw_input ?? null,
          created_at: "2026-12-14T10:00:00Z",
          updated_at: "2026-12-14T10:00:00Z",
        };
        savedTasks.push(created);
        return new Response(JSON.stringify(created), {
          status: 201,
          headers: { "Content-Type": "application/json" },
        });
      }

      if (url.includes("/api/v1/tasks")) {
        return new Response(
          JSON.stringify({
            items: savedTasks,
            total: savedTasks.length,
            limit: 50,
            offset: 0,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }

      return new Response(JSON.stringify({ detail: "Unexpected route" }), {
        status: 404,
      });
    });
    vi.stubGlobal("fetch", fetchMock);

    renderWithProviders(<TasksPage />);

    // Wait past initial debounce and verify empty state
    expect(await screen.findByText("No matching tasks")).toBeInTheDocument();

    // Extract draft — must NOT auto-save before user clicks Confirm & Save Task
    await user.type(
      screen.getByPlaceholderText(/Describe what you need to get done/i),
      "Prepare OS Presentation by Dec 16 high priority"
    );
    await user.click(screen.getByRole("button", { name: /Extract Draft/i }));

    expect(
      await screen.findByText(/Review Gemini Extracted Draft/i)
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Duration defaulted to 60 minutes/i)
    ).toBeInTheDocument();
    expect(savedTasks).toHaveLength(0);

    await user.click(screen.getByRole("button", { name: /Confirm & Save Task/i }));
    await waitFor(() => {
      expect(savedTasks).toHaveLength(1);
    });
    expect(await screen.findByText("Prepare OS Presentation")).toBeInTheDocument();
  });

  it("ProposalCard triggers approve and reject callbacks cleanly", async () => {
    const user = userEvent.setup();
    const onApprove = vi.fn();
    const onReject = vi.fn();
    const proposal: ScheduleProposalResponse = {
      id: "prop-1",
      user_id: "user-1",
      title: "Morning Adaptive Plan",
      description: "Rebalances delayed work",
      proposal_type: "RECOVERY",
      status: "PENDING",
      created_at: "2026-12-14T10:00:00Z",
      decision_at: null,
      items: [
        {
          id: "item-1",
          proposal_id: "prop-1",
          schedule_block_id: null,
          task_id: "task-1",
          action_type: "CREATE",
          title: "Algorithm Practice",
          previous_start_time: null,
          previous_end_time: null,
          proposed_start_time: "2026-12-14T11:00:00Z",
          proposed_end_time: "2026-12-14T12:00:00Z",
          reason: "Fits before deadline",
          created_at: "2026-12-14T10:00:00Z",
        },
      ],
    };

    render(
      <ProposalCard
        proposal={proposal}
        timezone="UTC"
        busyProposalId={null}
        onApprove={onApprove}
        onReject={onReject}
      />
    );

    await user.click(screen.getByRole("button", { name: /Approve & Apply/i }));
    await user.click(screen.getByRole("button", { name: /Reject/i }));
    expect(onApprove).toHaveBeenCalledWith("prop-1");
    expect(onReject).toHaveBeenCalledWith("prop-1");
  });

  it("AnalyticsPage waits for Apply Filters before sending new timezone queries", async () => {
    const user = userEvent.setup();
    const analyticsCalls: string[] = [];

    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      analyticsCalls.push(String(input));
      return new Response(
        JSON.stringify({
          timezone: "UTC",
          start_date: "2026-12-08",
          end_date: "2026-12-14",
          generated_at_utc: "2026-12-14T10:00:00Z",
          total_tasks_count: 1,
          eligible_tasks_count: 1,
          completed_tasks_count: 0,
          active_tasks_count: 1,
          cancelled_tasks_count: 0,
          task_completion_rate: {
            value: 0,
            available: true,
            numerator: 0,
            denominator: 1,
            unavailable_reason: null,
          },
          block_completion_rate: {
            value: null,
            available: false,
            numerator: 0,
            denominator: 0,
            unavailable_reason: "No blocks",
          },
          planned_vs_actual: {
            status: "UNAVAILABLE",
            reliable_task_count: 0,
            total_evaluated_tasks: 0,
            planned_task_estimated_minutes: 60,
            planned_schedule_block_minutes: 0,
            completed_block_minutes: 0,
            actual_logged_minutes: null,
            variance_minutes: null,
            estimation_accuracy_percent: null,
            limitation_note: "No completed logs",
          },
          focus_summary: {
            planned_focus_minutes: 0,
            completed_focus_minutes: 0,
            in_progress_focus_minutes: 0,
            missed_focus_minutes: 0,
            planned_blocks_count: 0,
            completed_blocks_count: 0,
            missed_blocks_count: 0,
            focus_execution_rate: {
              value: null,
              available: false,
              numerator: 0,
              denominator: 0,
              unavailable_reason: "No planned blocks",
            },
            average_completed_focus_block_minutes: {
              value_minutes: null,
              available: false,
              sample_count: 0,
              unavailable_reason: "None",
            },
            longest_completed_focus_block_minutes: {
              value_minutes: null,
              available: false,
              sample_count: 0,
              unavailable_reason: "None",
            },
          },
          delayed_and_overdue_tasks: [],
          delayed_tasks_count: 0,
          overdue_tasks_count: 0,
          frequently_postponed_tasks: [],
          completion_patterns: {
            by_priority: [],
            by_time_of_day: [],
            peak_productive_day_of_week: null,
            peak_productive_window: null,
            current_streak_days: 0,
            longest_streak_days: 0,
          },
          recovery_summary: {
            delay_logs_count: 0,
            interruption_logs_count: 0,
            total_delay_minutes_logged: 0,
            total_interruption_minutes_logged: 0,
            missed_blocks_count: 0,
            recovery_proposals_total: 0,
            recovery_proposals_approved: 0,
            recovery_proposals_rejected: 0,
            recovery_proposals_pending: 0,
          },
          daily_breakdown: [],
          weekly_breakdown: [],
          insights: [],
          recommendations: [],
          data_limitations: ["No completed logs"],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      );
    });
    vi.stubGlobal("fetch", fetchMock);

    renderWithProviders(<AnalyticsPage />);
    expect(await screen.findByText("0%")).toBeInTheDocument();
    expect(analyticsCalls).toHaveLength(1);

    const tzInput = screen.getByPlaceholderText("UTC");
    await user.clear(tzInput);
    await user.type(tzInput, "Asia/Kolkata");
    // Must not fire per-keystroke 422s while typing
    expect(analyticsCalls).toHaveLength(1);

    await user.click(screen.getByRole("button", { name: "Apply Filters" }));
    await waitFor(() => {
      expect(analyticsCalls).toHaveLength(2);
    });
    expect(analyticsCalls[1]).toContain("timezone=Asia%2FKolkata");
  });
});
