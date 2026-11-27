import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { loadPrefs } from "../state/prefs";
import { severityTone } from "../components/SeverityTag";

describe("theme default", () => {
  beforeEach(() => {
    const m = new Map<string, string>();
    vi.stubGlobal("localStorage", {
      getItem: (k: string) => m.get(k) ?? null,
      setItem: (k: string, v: string) => void m.set(k, v),
    });
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("is the dark theme when nothing is stored", () => {
    expect(loadPrefs().theme).toBe("desk");
  });

  it("keeps a stored light choice", () => {
    localStorage.setItem("uc.theme", "classic");
    expect(loadPrefs().theme).toBe("classic");
  });
});

describe("severity scale: Thông tin < Chú ý < Cảnh báo < Từ chối", () => {
  it.each([
    ["INFO", "alert", "info"],
    ["WARN", "alert", "notice"],
    ["ALERT", "alert", "warn"],
    ["HIGH", "alert", "warn"],
    ["INFO", "severity", "info"],
    ["PASS", "severity", "info"],
    ["WARN", "severity", "warn"],
    ["REJECT", "severity", "reject"],
    ["PULL", "class", "warn"],
    ["STEALTH_ACCUMULATION", "class", "warn"],
    ["STEALTH_DISTRIBUTION", "class", "warn"],
    ["WALL", "class", "notice"],
    ["STALE", "severity", "stale"],
  ] as const)("%s (%s) → %s", (value, kind, tone) => {
    expect(severityTone(value, kind)).toBe(tone);
  });
});
