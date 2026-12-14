import { describe, expect, it } from "vitest";
import {
  durationBetweenMinutes,
  formatDateTimeInZone,
  formatMinutes,
  getLocalDateKey,
  localDateTimeInputToUtcIso,
} from "../utils/datetime";

describe("datetime utilities", () => {
  it("converts UTC timestamps accurately across timezone midnight boundaries", () => {
    const utcMidnightBoundary = "2026-12-13T20:00:00Z";
    expect(getLocalDateKey(utcMidnightBoundary, "UTC")).toBe("2026-12-13");
    expect(getLocalDateKey(utcMidnightBoundary, "Asia/Kolkata")).toBe("2026-12-14");
    expect(formatDateTimeInZone(null, "UTC")).toBe("—");
  });

  it("formats durations and converts local datetime inputs to UTC ISO", () => {
    expect(formatMinutes(95)).toBe("1h 35m");
    expect(formatMinutes(-15)).toBe("-15m");
    expect(
      durationBetweenMinutes("2026-12-14T10:00:00Z", "2026-12-14T11:30:00Z")
    ).toBe(90);
    const iso = localDateTimeInputToUtcIso("2026-12-14T15:30");
    expect(iso).toMatch(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/);
    expect(localDateTimeInputToUtcIso("")).toBeNull();
  });
});
