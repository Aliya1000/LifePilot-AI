/** Shared TypeScript interfaces matching the LifePilot AI FastAPI v1 schemas. */

export type TaskPriority = "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";

export type TaskStatus =
  | "TODO"
  | "SCHEDULED"
  | "IN_PROGRESS"
  | "DELAYED"
  | "COMPLETED"
  | "CANCELLED";

export type BlockType =
  | "TASK"
  | "FIXED_EVENT"
  | "BREAK"
  | "EXTERNAL_CALENDAR";

export type BlockStatus =
  | "PLANNED"
  | "IN_PROGRESS"
  | "COMPLETED"
  | "MISSED"
  | "CANCELLED";

export type ProposalType =
  | "INITIAL_PLAN"
  | "ADAPTIVE_RESCHEDULE"
  | "RECOVERY"
  | "WHAT_IF_COMMIT";

export type ProposalStatus = "PENDING" | "APPROVED" | "REJECTED" | "EXPIRED";

export type ProposalActionType = "CREATE" | "MOVE" | "CANCEL";

export type MetricStatus = "AVAILABLE" | "PARTIAL" | "UNAVAILABLE";

export type SimulationDiffStatus = "UNCHANGED" | "MOVED" | "ADDED" | "REMOVED";

/* ---------- Auth ---------- */

export interface UserResponse {
  id: string;
  name: string;
  email: string;
  timezone: string;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: UserResponse;
}

export interface RegisterRequest {
  name: string;
  email: string;
  password: string;
  timezone: string;
}

export interface LoginRequest {
  email: string;
  password: string;
}

/* ---------- Tasks & Gemini Extraction ---------- */

export interface TaskCreate {
  title: string;
  description?: string | null;
  deadline?: string | null;
  estimated_duration_minutes: number;
  remaining_duration_minutes?: number | null;
  priority?: TaskPriority;
  status?: TaskStatus;
  splittable?: boolean;
  raw_input?: string | null;
}

export interface TaskUpdate {
  title?: string | null;
  description?: string | null;
  deadline?: string | null;
  estimated_duration_minutes?: number | null;
  remaining_duration_minutes?: number | null;
  priority?: TaskPriority | null;
  status?: TaskStatus | null;
  splittable?: boolean | null;
}

export interface TaskResponse {
  id: string;
  user_id: string;
  title: string;
  description: string | null;
  deadline: string | null;
  estimated_duration_minutes: number;
  remaining_duration_minutes: number;
  priority: TaskPriority;
  status: TaskStatus;
  splittable: boolean;
  raw_input: string | null;
  created_at: string;
  updated_at: string;
}

export interface TaskListResponse {
  items: TaskResponse[];
  total: number;
  limit: number;
  offset: number;
}

export interface TaskDraft {
  title: string;
  description: string | null;
  deadline: string | null;
  estimated_duration_minutes: number | null;
  priority: TaskPriority;
  splittable: boolean;
  raw_input: string;
}

export interface TaskExtractionResponse {
  draft: TaskDraft;
  missing_fields: string[];
  assumed_fields: string[];
  invalid_fields: string[];
  warnings: string[];
  requires_user_correction: boolean;
  confidence: number | null;
}

/* ---------- Schedule & Proposals ---------- */

export interface ScheduleBlockCreate {
  title: string;
  start_time: string;
  end_time: string;
  block_type?: BlockType;
  is_locked?: boolean;
  task_id?: string | null;
}

export interface ScheduleBlockResponse {
  id: string;
  user_id: string;
  task_id: string | null;
  title: string;
  start_time: string;
  end_time: string;
  block_type: BlockType;
  status: BlockStatus;
  is_locked: boolean;
  external_source: string | null;
  external_event_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface ScheduleConflictResponse {
  block_a_id: string | null;
  block_a_title: string;
  block_a_start: string;
  block_a_end: string;
  block_b_id: string | null;
  block_b_title: string;
  block_b_start: string;
  block_b_end: string;
  overlap_minutes: number;
}

export interface ScheduleGenerateRequest {
  horizon_days?: number;
  task_ids?: string[] | null;
  title?: string | null;
}

export interface ScheduleProposalItemResponse {
  id: string;
  proposal_id: string;
  schedule_block_id: string | null;
  task_id: string | null;
  action_type: ProposalActionType;
  title: string;
  previous_start_time: string | null;
  previous_end_time: string | null;
  proposed_start_time: string | null;
  proposed_end_time: string | null;
  reason: string | null;
  created_at: string;
}

export interface ScheduleProposalResponse {
  id: string;
  user_id: string;
  title: string;
  description: string | null;
  proposal_type: ProposalType;
  status: ProposalStatus;
  created_at: string;
  decision_at: string | null;
  items: ScheduleProposalItemResponse[];
}

export interface DeadlineRiskWarningResponse {
  task_id: string;
  title: string;
  deadline: string;
  unscheduled_minutes: number;
  message: string;
}

export interface UnscheduledTaskResponse {
  task_id: string;
  title: string;
  requested_minutes: number;
  scheduled_minutes: number;
  unscheduled_minutes: number;
  reason: string;
}

export interface ScheduleGenerateResponse {
  proposal: ScheduleProposalResponse | null;
  unscheduled_tasks: UnscheduledTaskResponse[];
  deadline_warnings: DeadlineRiskWarningResponse[];
  planning_start_utc: string;
  planning_end_utc: string;
}

/* ---------- Recovery ---------- */

export interface TaskDelayRequest {
  task_id: string;
  extra_minutes?: number | null;
  new_remaining_minutes?: number | null;
  reason?: string | null;
  horizon_days?: number;
}

export interface InterruptionRequest {
  start_time: string;
  duration_minutes: number;
  title?: string;
  affected_task_id?: string | null;
  notes?: string | null;
  horizon_days?: number;
}

export interface RecoveryAnalyzeRequest {
  horizon_days?: number;
  include_missed_blocks?: boolean;
  delayed_task_ids?: string[] | null;
}

export interface RecoveryProposalResponse {
  proposal: ScheduleProposalResponse | null;
  missed_block_ids: string[];
  affected_task_ids: string[];
  unscheduled_tasks: UnscheduledTaskResponse[];
  deadline_warnings: DeadlineRiskWarningResponse[];
  planning_start_utc: string;
  planning_end_utc: string;
}

export interface RecoveryStatusResponse {
  missed_blocks: ScheduleBlockResponse[];
  delayed_tasks: TaskResponse[];
  pending_recovery_proposals: ScheduleProposalResponse[];
}

/* ---------- What-If Simulator ---------- */

export interface WhatIfTaskOverrideRequest {
  task_id: string;
  remaining_duration_minutes?: number | null;
  deadline?: string | null;
  clear_deadline?: boolean;
  priority?: TaskPriority | null;
  splittable?: boolean | null;
  exclude_from_schedule?: boolean;
}

export interface WhatIfHypotheticalTaskRequest {
  title: string;
  duration_minutes: number;
  priority?: TaskPriority;
  deadline?: string | null;
  splittable?: boolean;
}

export interface WhatIfInterruptionRequest {
  start_time: string;
  duration_minutes: number;
  title?: string;
}

export interface WhatIfSimulateRequest {
  horizon_days?: number;
  replan_movable_blocks?: boolean;
  task_overrides?: WhatIfTaskOverrideRequest[];
  hypothetical_tasks?: WhatIfHypotheticalTaskRequest[];
  interruptions?: WhatIfInterruptionRequest[];
}

export interface SimulatedBlockViewResponse {
  block_id: string | null;
  task_id: string | null;
  title: string;
  start_time: string;
  end_time: string;
  block_type: BlockType;
  is_locked: boolean;
  is_immovable: boolean;
}

export interface SimulationBlockDiffResponse {
  status: SimulationDiffStatus;
  title: string;
  task_id: string | null;
  block_id: string | null;
  previous_start_time: string | null;
  previous_end_time: string | null;
  simulated_start_time: string | null;
  simulated_end_time: string | null;
}

export interface SimulationMetricsResponse {
  original_scheduled_minutes: number;
  simulated_scheduled_minutes: number;
  scheduled_minutes_delta: number;
  original_block_count: number;
  simulated_block_count: number;
  moved_blocks_count: number;
  added_blocks_count: number;
  removed_blocks_count: number;
  original_conflicts_count: number;
  simulated_conflicts_count: number;
  deadline_warnings_count: number;
  unscheduled_tasks_count: number;
}

export interface WhatIfSimulateResponse {
  original_blocks: SimulatedBlockViewResponse[];
  simulated_blocks: SimulatedBlockViewResponse[];
  block_diffs: SimulationBlockDiffResponse[];
  metrics: SimulationMetricsResponse;
  conflicts: ScheduleConflictResponse[];
  unscheduled_tasks: UnscheduledTaskResponse[];
  deadline_warnings: DeadlineRiskWarningResponse[];
  planning_start_utc: string;
  planning_end_utc: string;
}

/* ---------- Productivity Analytics ---------- */

export interface RateMetricResponse {
  value: number | null;
  available: boolean;
  numerator: number;
  denominator: number;
  unavailable_reason: string | null;
}

export interface OptionalDurationMetricResponse {
  value_minutes: number | null;
  available: boolean;
  sample_count: number;
  unavailable_reason: string | null;
}

export interface PlannedVsActualResponse {
  status: MetricStatus;
  reliable_task_count: number;
  total_evaluated_tasks: number;
  planned_task_estimated_minutes: number;
  planned_schedule_block_minutes: number;
  completed_block_minutes: number;
  actual_logged_minutes: number | null;
  variance_minutes: number | null;
  estimation_accuracy_percent: number | null;
  limitation_note: string | null;
}

export interface DelayedOrOverdueTaskResponse {
  task_id: string;
  title: string;
  priority: TaskPriority;
  status: TaskStatus;
  deadline: string | null;
  estimated_duration_minutes: number;
  remaining_duration_minutes: number;
  is_delayed: boolean;
  is_overdue: boolean;
  overdue_minutes: number | null;
  delay_logs_count: number;
  extra_delayed_minutes: number;
}

export interface PostponedTaskResponse {
  task_id: string;
  title: string;
  priority: TaskPriority;
  status: TaskStatus;
  missed_blocks_count: number;
  delay_logs_count: number;
  interruption_or_skip_logs_count: number;
  rescheduled_moves_count: number;
  total_postponements: number;
}

export interface PriorityBreakdownResponse {
  priority: TaskPriority;
  total_tasks: number;
  completed_tasks: number;
  completion_rate: RateMetricResponse;
}

export interface TimeWindowProductivityResponse {
  window_name: string;
  label: string;
  completed_events: number;
  completed_focus_minutes: number;
}

export interface DailyProductivityPointResponse {
  date: string;
  completed_tasks: number;
  completed_blocks: number;
  missed_blocks: number;
  planned_focus_minutes: number;
  completed_focus_minutes: number;
  delay_logs: number;
  interruption_logs: number;
  block_completion_rate: RateMetricResponse;
}

export interface WeeklyProductivityPointResponse {
  iso_year: number;
  iso_week: number;
  week_start_date: string;
  week_end_date: string;
  completed_tasks: number;
  completed_blocks: number;
  missed_blocks: number;
  planned_focus_minutes: number;
  completed_focus_minutes: number;
  delay_logs: number;
  interruption_logs: number;
  block_completion_rate: RateMetricResponse;
}

export interface FocusTimeSummaryResponse {
  planned_focus_minutes: number;
  completed_focus_minutes: number;
  in_progress_focus_minutes: number;
  missed_focus_minutes: number;
  planned_blocks_count: number;
  completed_blocks_count: number;
  missed_blocks_count: number;
  focus_execution_rate: RateMetricResponse;
  average_completed_focus_block_minutes: OptionalDurationMetricResponse;
  longest_completed_focus_block_minutes: OptionalDurationMetricResponse;
}

export interface CompletionPatternSummaryResponse {
  by_priority: PriorityBreakdownResponse[];
  by_time_of_day: TimeWindowProductivityResponse[];
  peak_productive_day_of_week: string | null;
  peak_productive_window: string | null;
  current_streak_days: number;
  longest_streak_days: number;
}

export interface RecoveryActivitySummaryResponse {
  delay_logs_count: number;
  interruption_logs_count: number;
  total_delay_minutes_logged: number;
  total_interruption_minutes_logged: number;
  missed_blocks_count: number;
  recovery_proposals_total: number;
  recovery_proposals_approved: number;
  recovery_proposals_rejected: number;
  recovery_proposals_pending: number;
}

export interface ProductivityInsightResponse {
  code: string;
  category: string;
  severity: string;
  title: string;
  message: string;
  supporting_metric: string | null;
}

export interface ProductivityRecommendationResponse {
  code: string;
  priority: string;
  title: string;
  action: string;
  reason: string;
}

export interface ProductivityAnalyticsResponse {
  timezone: string;
  start_date: string;
  end_date: string;
  generated_at_utc: string;
  total_tasks_count: number;
  eligible_tasks_count: number;
  completed_tasks_count: number;
  active_tasks_count: number;
  cancelled_tasks_count: number;
  task_completion_rate: RateMetricResponse;
  block_completion_rate: RateMetricResponse;
  planned_vs_actual: PlannedVsActualResponse;
  focus_summary: FocusTimeSummaryResponse;
  delayed_and_overdue_tasks: DelayedOrOverdueTaskResponse[];
  delayed_tasks_count: number;
  overdue_tasks_count: number;
  frequently_postponed_tasks: PostponedTaskResponse[];
  completion_patterns: CompletionPatternSummaryResponse;
  recovery_summary: RecoveryActivitySummaryResponse;
  daily_breakdown: DailyProductivityPointResponse[];
  weekly_breakdown: WeeklyProductivityPointResponse[];
  insights: ProductivityInsightResponse[];
  recommendations: ProductivityRecommendationResponse[];
  data_limitations: string[];
}

export interface ProductivityOverviewResponse {
  timezone: string;
  start_date: string;
  end_date: string;
  generated_at_utc: string;
  completed_tasks_count: number;
  eligible_tasks_count: number;
  task_completion_rate: RateMetricResponse;
  focus_execution_rate: RateMetricResponse;
  completed_focus_minutes: number;
  planned_vs_actual: PlannedVsActualResponse;
  delayed_tasks_count: number;
  overdue_tasks_count: number;
  frequently_postponed_count: number;
  current_streak_days: number;
  top_insights: ProductivityInsightResponse[];
  top_recommendations: ProductivityRecommendationResponse[];
  data_limitations: string[];
}
