/**
 * Public frontend environment configuration.
 * Never store secrets or API keys here.
 */
export const env = {
  apiBaseUrl: import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000",
} as const;
