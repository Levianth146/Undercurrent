import { describe, expect, it } from "vitest";
import { parseSessionInput, stepSession } from "./SessionDatePicker";

const SESSIONS = ["2026-11-16", "2026-11-19", "2026-11-20", "2026-11-23", "2026-11-25"];

describe("stepSession", () => {
  it("skips weekends, holidays and days without data", () => {
    expect(stepSession(SESSIONS, "2026-11-20", 1)).toBe("2026-11-23");
    expect(stepSession(SESSIONS, "2026-11-23", 1)).toBe("2026-11-25");
    expect(stepSession(SESSIONS, "2026-11-19", -1)).toBe("2026-11-16");
  });

  it("works from a date that is not itself a session", () => {
    expect(stepSession(SESSIONS, "2026-11-24", -1)).toBe("2026-11-23");
    expect(stepSession(SESSIONS, "2026-11-24", 1)).toBe("2026-11-25");
  });

  it("stops at the edges", () => {
    expect(stepSession(SESSIONS, "2026-11-16", -1)).toBeNull();
    expect(stepSession(SESSIONS, "2026-11-25", 1)).toBeNull();
    expect(stepSession([], "2026-11-25", 1)).toBeNull();
  });
});

describe("parseSessionInput", () => {
  it("accepts ISO and vi day-first", () => {
    expect(parseSessionInput("2026-11-19")).toBe("2026-11-19");
    expect(parseSessionInput("19/11/2026")).toBe("2026-11-19");
    expect(parseSessionInput("9/1/2026")).toBe("2026-01-09");
  });

  it("rejects partial input", () => {
    expect(parseSessionInput("2026-11")).toBeNull();
    expect(parseSessionInput("19/11")).toBeNull();
  });
});
