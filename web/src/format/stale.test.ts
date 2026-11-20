import { describe, expect, it } from "vitest";
import { isLiveStale } from "./stale";

describe("isLiveStale", () => {
  it("flags LIVE older than 60s", () => {
    const now = Date.parse("2026-11-16T10:00:00+07:00");
    expect(isLiveStale("LIVE", "2026-11-16T09:58:00+07:00", now)).toBe(true);
  });
  it("ignores REPLAY", () => {
    const now = Date.parse("2026-11-16T10:00:00+07:00");
    expect(isLiveStale("REPLAY", "2026-11-16T09:00:00+07:00", now)).toBe(false);
  });
});
