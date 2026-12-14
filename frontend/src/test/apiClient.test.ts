import { describe, expect, it, vi } from "vitest";
import {
  ApiError,
  apiRequest,
  getAuthToken,
  setAuthToken,
  setUnauthorizedHandler,
} from "../api/client";

describe("apiClient", () => {
  it("keeps JWT token strictly in memory and attaches Bearer header", async () => {
    setAuthToken("jwt-memory-token");
    expect(getAuthToken()).toBe("jwt-memory-token");
    expect(window.localStorage.length).toBe(0);
    expect(window.sessionStorage.length).toBe(0);

    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      })
    );
    vi.stubGlobal("fetch", fetchMock);

    const data = await apiRequest<{ ok: boolean }>("/api/v1/auth/me");
    expect(data).toEqual({ ok: true });

    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect((init.headers as Record<string, string>).Authorization).toBe(
      "Bearer jwt-memory-token"
    );

    setAuthToken(null);
  });

  it("parses FastAPI validation array details and triggers 401 handler", async () => {
    const onUnauthorized = vi.fn();
    setUnauthorizedHandler(onUnauthorized);
    setAuthToken("expired-jwt");

    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            detail: [{ loc: ["body", "timezone"], msg: "Unsupported IANA timezone" }],
          }),
          { status: 422, headers: { "Content-Type": "application/json" } }
        )
      )
    );

    await expect(
      apiRequest("/api/v1/analytics/overview", { query: { timezone: "Bad/Zone" } })
    ).rejects.toThrow("body.timezone: Unsupported IANA timezone");

    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: "Not authenticated." }), {
          status: 401,
          headers: { "Content-Type": "application/json" },
        })
      )
    );

    await expect(apiRequest("/api/v1/auth/me")).rejects.toMatchObject({
      status: 401,
      message: "Not authenticated.",
    });
    expect(onUnauthorized).toHaveBeenCalledTimes(1);

    setAuthToken(null);
    setUnauthorizedHandler(null);
  });

  it("handles 204 No Content and network failures cleanly", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(new Response(null, { status: 204 })));
    const empty = await apiRequest<void>("/api/v1/tasks/123", { method: "DELETE" });
    expect(empty).toBeUndefined();

    vi.stubGlobal("fetch", vi.fn().mockRejectedValueOnce(new Error("ECONNREFUSED")));
    await expect(apiRequest("/health", { auth: false })).rejects.toBeInstanceOf(
      ApiError
    );
  });
});
