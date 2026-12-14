import { apiRequest } from "./client";
import type {
  WhatIfSimulateRequest,
  WhatIfSimulateResponse,
} from "../types/api";

export function simulateWhatIf(
  payload: WhatIfSimulateRequest
): Promise<WhatIfSimulateResponse> {
  return apiRequest<WhatIfSimulateResponse>("/api/v1/what-if/simulate", {
    method: "POST",
    body: payload,
  });
}
