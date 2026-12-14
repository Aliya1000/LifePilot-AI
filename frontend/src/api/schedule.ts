import { apiRequest } from "./client";
import type {
  ProposalStatus,
  ScheduleBlockCreate,
  ScheduleBlockResponse,
  ScheduleConflictResponse,
  ScheduleGenerateRequest,
  ScheduleGenerateResponse,
  ScheduleProposalResponse,
} from "../types/api";

export function listScheduleBlocks(params?: {
  start_after?: string;
  end_before?: string;
}): Promise<ScheduleBlockResponse[]> {
  return apiRequest<ScheduleBlockResponse[]>("/api/v1/schedule/blocks", {
    method: "GET",
    query: {
      start_after: params?.start_after,
      end_before: params?.end_before,
    },
  });
}

export function createScheduleBlock(
  payload: ScheduleBlockCreate
): Promise<ScheduleBlockResponse> {
  return apiRequest<ScheduleBlockResponse>("/api/v1/schedule/blocks", {
    method: "POST",
    body: payload,
  });
}

export function deleteScheduleBlock(blockId: string): Promise<void> {
  return apiRequest<void>(`/api/v1/schedule/blocks/${blockId}`, {
    method: "DELETE",
  });
}

export function getScheduleConflicts(): Promise<ScheduleConflictResponse[]> {
  return apiRequest<ScheduleConflictResponse[]>("/api/v1/schedule/conflicts", {
    method: "GET",
  });
}

export function generateSchedule(
  payload: ScheduleGenerateRequest = {}
): Promise<ScheduleGenerateResponse> {
  return apiRequest<ScheduleGenerateResponse>("/api/v1/schedule/generate", {
    method: "POST",
    body: payload,
  });
}

export function listProposals(
  status?: ProposalStatus
): Promise<ScheduleProposalResponse[]> {
  return apiRequest<ScheduleProposalResponse[]>("/api/v1/proposals", {
    method: "GET",
    query: { status },
  });
}

export function approveProposal(
  proposalId: string
): Promise<ScheduleProposalResponse> {
  return apiRequest<ScheduleProposalResponse>(
    `/api/v1/proposals/${proposalId}/approve`,
    {
      method: "POST",
    }
  );
}

export function rejectProposal(
  proposalId: string
): Promise<ScheduleProposalResponse> {
  return apiRequest<ScheduleProposalResponse>(
    `/api/v1/proposals/${proposalId}/reject`,
    {
      method: "POST",
    }
  );
}
