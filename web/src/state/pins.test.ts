import { describe, expect, it } from "vitest";
import { effectiveContext } from "./pins";

describe("effectiveContext", () => {
  it("uses shared when unpinned", () => {
    expect(effectiveContext({ date: "2026-11-16", slot: "10:30" }, { pinned: false })).toEqual({
      date: "2026-11-16",
      slot: "10:30",
    });
  });
  it("uses pin when pinned", () => {
    expect(
      effectiveContext(
        { date: "2026-11-16", slot: "10:30" },
        { pinned: true, date: "2026-11-17", slot: "11:25" },
      ),
    ).toEqual({ date: "2026-11-17", slot: "11:25" });
  });
});
