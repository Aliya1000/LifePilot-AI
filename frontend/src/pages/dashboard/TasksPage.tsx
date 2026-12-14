import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  AlertTriangle,
  Check,
  Edit3,
  Plus,
  Search,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import {
  createTask,
  deleteTask,
  extractTaskFromNaturalLanguage,
  listTasks,
  updateTask,
} from "../../api/tasks";
import GlassCard from "../../components/common/GlassCard";
import {
  EmptyState,
  ErrorAlert,
  LoadingState,
  PageHeader,
  SuccessBanner,
} from "../../components/ui/StateFeedback";
import { PriorityBadge, StatusBadge } from "../../components/ui/StatusBadge";
import { useAuth } from "../../context/AuthContext";
import type {
  TaskExtractionResponse,
  TaskPriority,
  TaskResponse,
  TaskStatus,
} from "../../types/api";
import {
  formatDateTimeInZone,
  formatMinutes,
  localDateTimeInputToUtcIso,
  utcIsoToLocalDateTimeInput,
} from "../../utils/datetime";

interface TaskFormState {
  title: string;
  description: string;
  priority: TaskPriority;
  status: TaskStatus;
  estimatedDuration: string;
  remainingDuration: string;
  deadlineLocal: string;
  splittable: boolean;
  rawInput: string | null;
}

const INITIAL_FORM: TaskFormState = {
  title: "",
  description: "",
  priority: "MEDIUM",
  status: "TODO",
  estimatedDuration: "60",
  remainingDuration: "",
  deadlineLocal: "",
  splittable: true,
  rawInput: null,
};

export default function TasksPage() {
  const { user } = useAuth();
  const tz = user?.timezone ?? "UTC";

  const [tasks, setTasks] = useState<TaskResponse[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Filters
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<TaskStatus | "">("");
  const [priorityFilter, setPriorityFilter] = useState<TaskPriority | "">("");

  // Gemini AI Extraction
  const [rawInput, setRawInput] = useState("");
  const [extracting, setExtracting] = useState(false);
  const [extraction, setExtraction] = useState<TaskExtractionResponse | null>(null);

  // Create / Edit Form
  const [editingTaskId, setEditingTaskId] = useState<string | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [form, setForm] = useState<TaskFormState>(INITIAL_FORM);
  const [saving, setSaving] = useState(false);

  const loadTasks = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const resp = await listTasks({
        search: search.trim() || undefined,
        status: statusFilter || undefined,
        priority: priorityFilter || undefined,
        limit: 100,
      });
      setTasks(resp.items);
      setTotal(resp.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load tasks.");
    } finally {
      setLoading(false);
    }
  }, [search, statusFilter, priorityFilter]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadTasks();
    }, 200);
    return () => window.clearTimeout(timer);
  }, [loadTasks]);

  const handleExtract = async (e: FormEvent) => {
    e.preventDefault();
    if (rawInput.trim().length < 3) return;
    setExtracting(true);
    setError(null);
    setSuccessMsg(null);
    try {
      const resp = await extractTaskFromNaturalLanguage(rawInput.trim());
      setExtraction(resp);
      setEditingTaskId(null);
      setForm({
        title: resp.draft.title,
        description: resp.draft.description ?? "",
        priority: resp.draft.priority,
        status: "TODO",
        estimatedDuration:
          resp.draft.estimated_duration_minutes !== null
            ? String(resp.draft.estimated_duration_minutes)
            : "",
        remainingDuration: "",
        deadlineLocal: utcIsoToLocalDateTimeInput(resp.draft.deadline),
        splittable: resp.draft.splittable,
        rawInput: resp.draft.raw_input,
      });
      setFormOpen(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "AI extraction failed.");
    } finally {
      setExtracting(false);
    }
  };

  const openCreateForm = () => {
    setExtraction(null);
    setEditingTaskId(null);
    setForm(INITIAL_FORM);
    setFormOpen(true);
  };

  const openEditForm = (task: TaskResponse) => {
    setExtraction(null);
    setEditingTaskId(task.id);
    setForm({
      title: task.title,
      description: task.description ?? "",
      priority: task.priority,
      status: task.status,
      estimatedDuration: String(task.estimated_duration_minutes),
      remainingDuration: String(task.remaining_duration_minutes),
      deadlineLocal: utcIsoToLocalDateTimeInput(task.deadline),
      splittable: task.splittable,
      rawInput: task.raw_input,
    });
    setFormOpen(true);
  };

  const handleSaveTask = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    setSuccessMsg(null);

    const est = Number.parseInt(form.estimatedDuration, 10);
    if (Number.isNaN(est) || est <= 0) {
      setError("Estimated duration must be a positive number of minutes.");
      setSaving(false);
      return;
    }

    const deadlineIso = localDateTimeInputToUtcIso(form.deadlineLocal);

    try {
      if (editingTaskId) {
        const rem = Number.parseInt(form.remainingDuration, 10);
        await updateTask(editingTaskId, {
          title: form.title.trim(),
          description: form.description.trim() || null,
          priority: form.priority,
          status: form.status,
          estimated_duration_minutes: est,
          remaining_duration_minutes: Number.isNaN(rem) ? undefined : rem,
          deadline: deadlineIso,
          splittable: form.splittable,
        });
        setSuccessMsg("Task updated successfully.");
      } else {
        const rem = form.remainingDuration.trim()
          ? Number.parseInt(form.remainingDuration, 10)
          : undefined;
        await createTask({
          title: form.title.trim(),
          description: form.description.trim() || null,
          priority: form.priority,
          estimated_duration_minutes: est,
          remaining_duration_minutes: rem,
          deadline: deadlineIso,
          splittable: form.splittable,
          raw_input: form.rawInput,
        });
        setSuccessMsg(
          extraction
            ? "Confirmed and saved extracted task."
            : "Task created successfully."
        );
        setRawInput("");
      }
      setFormOpen(false);
      setExtraction(null);
      setEditingTaskId(null);
      await loadTasks();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save task.");
    } finally {
      setSaving(false);
    }
  };

  const handleMarkCompleted = async (task: TaskResponse) => {
    setError(null);
    try {
      await updateTask(task.id, {
        status: "COMPLETED",
        remaining_duration_minutes: 0,
      });
      setSuccessMsg(`Marked '${task.title}' as completed.`);
      await loadTasks();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update task.");
    }
  };

  const handleDelete = async (task: TaskResponse) => {
    setError(null);
    try {
      await deleteTask(task.id);
      setSuccessMsg(`Deleted '${task.title}'.`);
      await loadTasks();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete task.");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Task Capture & Management"
        title="Tasks & Gemini AI Extractor"
        description="Describe tasks in plain English for Gemini draft extraction or create/edit tasks manually. Extracted drafts always require your confirmation."
        actions={
          <button
            type="button"
            onClick={openCreateForm}
            className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 to-purple-600 px-4 py-2 text-xs font-semibold text-white shadow-[0_0_20px_rgba(59,130,246,0.3)] hover:from-blue-500 hover:to-purple-500"
          >
            <Plus className="h-4 w-4" />
            New Manual Task
          </button>
        }
      />

      {error ? <ErrorAlert message={error} onRetry={() => void loadTasks()} /> : null}
      {successMsg ? (
        <SuccessBanner message={successMsg} onDismiss={() => setSuccessMsg(null)} />
      ) : null}

      {/* Gemini Natural-Language Extractor */}
      <GlassCard className="p-5" hoverGlow={false}>
        <div className="flex items-center gap-2 text-sm font-semibold text-white">
          <Sparkles className="h-4 w-4 text-purple-400" />
          <span>Natural Language Task Extraction (Gemini Draft Review)</span>
        </div>
        <p className="mt-1 text-xs text-slate-400">
          Example: &ldquo;Prepare DBMS lab viva slides for tomorrow 5pm, high priority,
          about 90 minutes, splittable&rdquo;. Extraction never saves automatically.
        </p>

        <form onSubmit={handleExtract} className="mt-3 flex flex-col gap-3 sm:flex-row">
          <input
            type="text"
            minLength={3}
            maxLength={1000}
            value={rawInput}
            onChange={(e) => setRawInput(e.target.value)}
            placeholder="Describe what you need to get done, deadline, duration, and priority..."
            className="flex-1 rounded-xl border border-white/10 bg-slate-950/70 px-4 py-2.5 text-sm text-white placeholder-slate-500 outline-none focus:border-blue-400"
          />
          <button
            type="submit"
            disabled={extracting || rawInput.trim().length < 3}
            className="inline-flex shrink-0 items-center justify-center gap-2 rounded-xl border border-purple-400/40 bg-purple-500/20 px-4 py-2.5 text-xs font-semibold text-purple-100 transition hover:bg-purple-500/30 disabled:opacity-50"
          >
            <Sparkles className="h-4 w-4" />
            {extracting ? "Extracting Draft..." : "Extract Draft"}
          </button>
        </form>
      </GlassCard>

      {/* Create / Edit / Draft Review Panel */}
      {formOpen ? (
        <GlassCard className="border-blue-400/35 p-5" hoverGlow={false}>
          <div className="flex items-center justify-between border-b border-white/10 pb-3">
            <div>
              <h2 className="text-base font-semibold text-white">
                {editingTaskId
                  ? "Edit Task"
                  : extraction
                  ? "Review Gemini Extracted Draft (Not Saved Yet)"
                  : "Create Task"}
              </h2>
              {extraction ? (
                <p className="mt-0.5 text-xs text-slate-400">
                  Confidence:{" "}
                  {extraction.confidence !== null
                    ? `${Math.round(extraction.confidence * 100)}%`
                    : "Not reported"}
                  {extraction.assumed_fields.length > 0
                    ? ` · Assumed: ${extraction.assumed_fields.join(", ")}`
                    : ""}
                  {extraction.missing_fields.length > 0
                    ? ` · Missing: ${extraction.missing_fields.join(", ")}`
                    : ""}
                </p>
              ) : null}
            </div>
            <button
              type="button"
              onClick={() => {
                setFormOpen(false);
                setExtraction(null);
              }}
              aria-label="Close task form"
              className="rounded-lg border border-white/10 p-1.5 text-slate-400 hover:text-white"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          {extraction &&
          (extraction.warnings.length > 0 || extraction.invalid_fields.length > 0) ? (
            <div className="mt-3 rounded-xl border border-amber-400/35 bg-amber-500/10 p-3 text-xs text-amber-200">
              <div className="flex items-center gap-1.5 font-semibold">
                <AlertTriangle className="h-4 w-4" />
                Review required before saving:
              </div>
              <ul className="mt-1 list-disc space-y-0.5 pl-5">
                {extraction.warnings.map((w, idx) => (
                  <li key={idx}>{w}</li>
                ))}
              </ul>
            </div>
          ) : null}

          <form onSubmit={handleSaveTask} className="mt-4 grid gap-4 sm:grid-cols-2">
            <div className="sm:col-span-2">
              <label className="mb-1 block text-xs font-medium text-slate-300">
                Title *
              </label>
              <input
                type="text"
                required
                maxLength={200}
                value={form.title}
                onChange={(e) => setForm({ ...form, title: e.target.value })}
                className="w-full rounded-xl border border-white/10 bg-slate-950/70 px-3.5 py-2 text-sm text-white outline-none focus:border-blue-400"
              />
            </div>

            <div className="sm:col-span-2">
              <label className="mb-1 block text-xs font-medium text-slate-300">
                Description
              </label>
              <textarea
                rows={2}
                value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })}
                className="w-full rounded-xl border border-white/10 bg-slate-950/70 px-3.5 py-2 text-sm text-white outline-none focus:border-blue-400"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300">
                Priority
              </label>
              <select
                value={form.priority}
                onChange={(e) =>
                  setForm({ ...form, priority: e.target.value as TaskPriority })
                }
                className="w-full rounded-xl border border-white/10 bg-slate-950/70 px-3.5 py-2 text-sm text-white outline-none focus:border-blue-400"
              >
                <option value="CRITICAL">CRITICAL</option>
                <option value="HIGH">HIGH</option>
                <option value="MEDIUM">MEDIUM</option>
                <option value="LOW">LOW</option>
              </select>
            </div>

            {editingTaskId ? (
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">
                  Status
                </label>
                <select
                  value={form.status}
                  onChange={(e) =>
                    setForm({ ...form, status: e.target.value as TaskStatus })
                  }
                  className="w-full rounded-xl border border-white/10 bg-slate-950/70 px-3.5 py-2 text-sm text-white outline-none focus:border-blue-400"
                >
                  <option value="TODO">TODO</option>
                  <option value="SCHEDULED">SCHEDULED</option>
                  <option value="IN_PROGRESS">IN_PROGRESS</option>
                  <option value="DELAYED">DELAYED</option>
                  <option value="COMPLETED">COMPLETED</option>
                  <option value="CANCELLED">CANCELLED</option>
                </select>
              </div>
            ) : null}

            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300">
                Estimated Duration (minutes) *
              </label>
              <input
                type="number"
                required
                min={1}
                max={10080}
                value={form.estimatedDuration}
                onChange={(e) =>
                  setForm({ ...form, estimatedDuration: e.target.value })
                }
                className="w-full rounded-xl border border-white/10 bg-slate-950/70 px-3.5 py-2 text-sm text-white outline-none focus:border-blue-400"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300">
                Remaining Duration (minutes)
              </label>
              <input
                type="number"
                min={0}
                max={10080}
                placeholder="Defaults to estimated duration"
                value={form.remainingDuration}
                onChange={(e) =>
                  setForm({ ...form, remainingDuration: e.target.value })
                }
                className="w-full rounded-xl border border-white/10 bg-slate-950/70 px-3.5 py-2 text-sm text-white outline-none focus:border-blue-400"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300">
                Deadline (local time, converted to UTC)
              </label>
              <input
                type="datetime-local"
                value={form.deadlineLocal}
                onChange={(e) => setForm({ ...form, deadlineLocal: e.target.value })}
                className="w-full rounded-xl border border-white/10 bg-slate-950/70 px-3.5 py-2 text-sm text-white outline-none focus:border-blue-400"
              />
            </div>

            <div className="flex items-center gap-2.5 pt-5">
              <input
                id="task-splittable"
                type="checkbox"
                checked={form.splittable}
                onChange={(e) => setForm({ ...form, splittable: e.target.checked })}
                className="h-4 w-4 rounded border-white/20 bg-slate-950"
              />
              <label htmlFor="task-splittable" className="text-xs text-slate-300">
                Splittable across multiple focus sessions
              </label>
            </div>

            <div className="flex justify-end gap-2.5 sm:col-span-2">
              <button
                type="button"
                onClick={() => {
                  setFormOpen(false);
                  setExtraction(null);
                }}
                className="rounded-xl border border-white/10 bg-white/5 px-4 py-2 text-xs font-semibold text-slate-300 hover:bg-white/10"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={saving}
                className="rounded-xl bg-gradient-to-r from-blue-600 to-purple-600 px-5 py-2 text-xs font-semibold text-white hover:from-blue-500 hover:to-purple-500 disabled:opacity-50"
              >
                {saving
                  ? "Saving..."
                  : editingTaskId
                  ? "Save Changes"
                  : extraction
                  ? "Confirm & Save Task"
                  : "Create Task"}
              </button>
            </div>
          </form>
        </GlassCard>
      ) : null}

      {/* Filter Toolbar */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search tasks..."
            className="w-full rounded-xl border border-white/10 bg-slate-900/60 py-2 pl-10 pr-4 text-sm text-white placeholder-slate-500 outline-none focus:border-blue-400"
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value as TaskStatus | "")}
          className="rounded-xl border border-white/10 bg-slate-900/60 px-3.5 py-2 text-xs text-slate-200 outline-none focus:border-blue-400"
        >
          <option value="">All Statuses</option>
          <option value="TODO">TODO</option>
          <option value="SCHEDULED">SCHEDULED</option>
          <option value="IN_PROGRESS">IN_PROGRESS</option>
          <option value="DELAYED">DELAYED</option>
          <option value="COMPLETED">COMPLETED</option>
          <option value="CANCELLED">CANCELLED</option>
        </select>
        <select
          value={priorityFilter}
          onChange={(e) => setPriorityFilter(e.target.value as TaskPriority | "")}
          className="rounded-xl border border-white/10 bg-slate-900/60 px-3.5 py-2 text-xs text-slate-200 outline-none focus:border-blue-400"
        >
          <option value="">All Priorities</option>
          <option value="CRITICAL">CRITICAL</option>
          <option value="HIGH">HIGH</option>
          <option value="MEDIUM">MEDIUM</option>
          <option value="LOW">LOW</option>
        </select>
      </div>

      {/* Task List */}
      {loading ? (
        <LoadingState message="Fetching tasks..." />
      ) : tasks.length === 0 ? (
        <EmptyState
          title="No matching tasks"
          description="Create a task manually or describe one above for Gemini draft extraction."
        />
      ) : (
        <div className="space-y-3">
          <p className="text-xs text-slate-400">Showing {tasks.length} of {total} task(s)</p>
          {tasks.map((task) => (
            <GlassCard key={task.id} className="p-4">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div className="min-w-0 space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-sm font-semibold text-white">{task.title}</h3>
                    <PriorityBadge priority={task.priority} />
                    <StatusBadge value={task.status} />
                    {task.splittable ? (
                      <span className="rounded-full border border-white/10 bg-white/5 px-2 py-0.5 text-[10px] text-slate-400">
                        Splittable
                      </span>
                    ) : null}
                  </div>
                  {task.description ? (
                    <p className="text-xs text-slate-400">{task.description}</p>
                  ) : null}
                  <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-slate-400">
                    <span>
                      Est: {formatMinutes(task.estimated_duration_minutes)} · Rem:{" "}
                      {formatMinutes(task.remaining_duration_minutes)}
                    </span>
                    <span>
                      Deadline: {formatDateTimeInZone(task.deadline, tz)}
                    </span>
                  </div>
                </div>

                <div className="flex shrink-0 items-center gap-2">
                  {task.status !== "COMPLETED" && task.status !== "CANCELLED" ? (
                    <button
                      type="button"
                      onClick={() => void handleMarkCompleted(task)}
                      title="Mark completed"
                      className="inline-flex items-center gap-1 rounded-lg border border-emerald-500/35 bg-emerald-500/10 px-2.5 py-1.5 text-xs font-medium text-emerald-300 hover:bg-emerald-500/20"
                    >
                      <Check className="h-3.5 w-3.5" />
                      Complete
                    </button>
                  ) : null}
                  <button
                    type="button"
                    onClick={() => openEditForm(task)}
                    title="Edit task"
                    className="inline-flex items-center gap-1 rounded-lg border border-white/10 bg-white/5 px-2.5 py-1.5 text-xs font-medium text-slate-300 hover:bg-white/10"
                  >
                    <Edit3 className="h-3.5 w-3.5" />
                    Edit
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleDelete(task)}
                    title="Delete task"
                    className="inline-flex items-center gap-1 rounded-lg border border-rose-500/30 bg-rose-500/10 px-2.5 py-1.5 text-xs font-medium text-rose-300 hover:bg-rose-500/20"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            </GlassCard>
          ))}
        </div>
      )}
    </div>
  );
}
