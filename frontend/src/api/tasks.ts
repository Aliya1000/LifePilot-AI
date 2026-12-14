import { apiRequest } from "./client";
import type {
  TaskCreate,
  TaskExtractionResponse,
  TaskListResponse,
  TaskPriority,
  TaskResponse,
  TaskStatus,
  TaskUpdate,
} from "../types/api";

export interface ListTasksParams {
  status?: TaskStatus;
  priority?: TaskPriority;
  due_before?: string;
  search?: string;
  limit?: number;
  offset?: number;
}

export function listTasks(params: ListTasksParams = {}): Promise<TaskListResponse> {
  return apiRequest<TaskListResponse>("/api/v1/tasks", {
    method: "GET",
    query: {
      status: params.status,
      priority: params.priority,
      due_before: params.due_before,
      search: params.search,
      limit: params.limit ?? 50,
      offset: params.offset ?? 0,
    },
  });
}

export function createTask(payload: TaskCreate): Promise<TaskResponse> {
  return apiRequest<TaskResponse>("/api/v1/tasks", {
    method: "POST",
    body: payload,
  });
}

export function updateTask(taskId: string, payload: TaskUpdate): Promise<TaskResponse> {
  return apiRequest<TaskResponse>(`/api/v1/tasks/${taskId}`, {
    method: "PATCH",
    body: payload,
  });
}

export function deleteTask(taskId: string): Promise<void> {
  return apiRequest<void>(`/api/v1/tasks/${taskId}`, {
    method: "DELETE",
  });
}

export function extractTaskFromNaturalLanguage(
  rawInput: string
): Promise<TaskExtractionResponse> {
  return apiRequest<TaskExtractionResponse>("/api/v1/tasks/extract", {
    method: "POST",
    body: { raw_input: rawInput },
  });
}
