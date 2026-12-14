import { apiRequest } from "./client";
import type {
  ProductivityAnalyticsResponse,
  ProductivityOverviewResponse,
} from "../types/api";

export interface AnalyticsFilterParams {
  start_date?: string;
  end_date?: string;
  timezone?: string;
}

export function getProductivityAnalytics(
  params: AnalyticsFilterParams = {}
): Promise<ProductivityAnalyticsResponse> {
  return apiRequest<ProductivityAnalyticsResponse>(
    "/api/v1/analytics/productivity",
    {
      method: "GET",
      query: {
        start_date: params.start_date,
        end_date: params.end_date,
        timezone: params.timezone,
      },
    }
  );
}

export function getProductivityOverview(
  params: AnalyticsFilterParams = {}
): Promise<ProductivityOverviewResponse> {
  return apiRequest<ProductivityOverviewResponse>(
    "/api/v1/analytics/overview",
    {
      method: "GET",
      query: {
        start_date: params.start_date,
        end_date: params.end_date,
        timezone: params.timezone,
      },
    }
  );
}
