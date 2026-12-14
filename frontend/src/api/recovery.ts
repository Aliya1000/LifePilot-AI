import { apiRequest } from "./client";
import type {
  InterruptionRequest,
  RecoveryAnalyzeRequest,
  RecoveryProposalResponse,
  RecoveryStatusResponse,
  TaskDelayRequest,
} from "../types/api";

export function getRecoveryStatus(): Promise<RecoveryStatusResponse> {
  return apiRequest<RecoveryStatusResponse>("/api/v1/recovery/status", {
    method: "GET",
  });
}

export function reportTaskDelay(
  payload: TaskDelayRequest
): Promise<RecoveryProposalResponse> {
  return apiRequest<RecoveryProposalResponse>("/api/v1/recovery/delay", {
    method: "POST",
    body: payload,
  });
}

export function reportInterruption(
  payload: InterruptionRequest
): Promise<RecoveryProposalResponse> {
  return apiRequest<RecoveryProposalResponse>("/api/v1/recovery/interruption", {
    method: "POST",
    body: payload,
  });
}

export function analyzeRecovery(
  payload: RecoveryAnalyzeRequest = {}
): Promise<RecoveryProposalResponse> {
  return apiRequest<RecoveryProposalResponse>("/api/v1/recovery/analyze", {
    method: "POST",
    body: payload,
  });
}
