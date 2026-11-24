import { describe, expect, it } from "vitest";
import {
  alertExplainLine,
  buildOverviewAlerts,
  displayMultiple,
  rankingFromForeignData,
  severityFromMultiple,
  withDisplaySeverity,
} from "./AlertsFeed";

/** Fixture shaped like GET /v1/foreign/{date}?at= — data is a ranking list. */
const FOREIGN_FIXTURE = [
  {
    rank: 1,
    symbol: "SSI",
    class: "STEALTH_DISTRIBUTION",
    open_alerts: [
      {
        alert_type: "STEALTH_DISTRIBUTION",
        severity: "INFO",
        ts: "2026-11-19T10:25:00+07:00",
      },
    ],
  },
  {
    rank: 2,
    symbol: "VIC",
    class: null,
    open_alerts: [],
  },
];

describe("AlertsFeed foreign ranking list", () => {
  it("reads open_alerts when API data is a bare list", () => {
    expect(rankingFromForeignData(FOREIGN_FIXTURE)).toHaveLength(2);
    const rows = buildOverviewAlerts(FOREIGN_FIXTURE, { alerts: [] });
    expect(rows.length).toBeGreaterThanOrEqual(1);
    expect(rows[0]?.symbol).toBe("SSI");
    expect(rows[0]?.module).toBe("A");
    expect(rows[0]?.severity).toBe("INFO");
  });

  it("also accepts {ranking: [...]} wrappers", () => {
    const rows = buildOverviewAlerts({ ranking: FOREIGN_FIXTURE }, null);
    expect(rows.length).toBeGreaterThanOrEqual(1);
  });

  it("excludes SWEEP book events", () => {
    const rows = buildOverviewAlerts([], {
      alerts: [
        { alert_type: "SWEEP", symbol: "VIC", severity: "INFO" },
        { alert_type: "PULL", symbol: "VIC", severity: "WARN", ts: "2026-11-19T10:00:00+07:00" },
      ],
    });
    expect(rows.every((r) => r.alert_type !== "SWEEP")).toBe(true);
    expect(rows.some((r) => r.alert_type === "PULL")).toBe(true);
  });
});

describe("alertExplainLine + severityFromMultiple (FORMULAS §A10 UI)", () => {
  it("cuts severity at 1× / 3× / 10× threshold", () => {
    expect(severityFromMultiple(1)).toBe("INFO");
    expect(severityFromMultiple(2.9)).toBe("INFO");
    expect(severityFromMultiple(3)).toBe("WARN");
    expect(severityFromMultiple(9.9)).toBe("WARN");
    expect(severityFromMultiple(10)).toBe("ALERT");
  });

  it("writes money/price Diễn giải without bare z", () => {
    const line = alertExplainLine("vi", {
      symbol: "SSI",
      class: "STEALTH_DISTRIBUTION",
      value: 30.71,
      threshold: 4,
      explanation: {
        z_a: -30.71,
        h: 4,
        dnfv_vnd: -2.4e9,
        window_dnfv_vnd: -2.4e9,
        r_run: 0,
        window_min: 12,
        direction: "SELL",
      },
    });
    expect(line).toMatch(/^SSI:/);
    expect(line).toMatch(/bán ròng/);
    expect(line).toMatch(/tỷ/);
    expect(line).toMatch(/12 phút/);
    expect(line).toMatch(/gấp ~/);
    expect(line).toMatch(/đứng yên/);
    expect(line).not.toMatch(/zA/);
    expect(line).not.toMatch(/30[,.]71\s*>\s*4/);
  });

  it("amount = window ΔNFV; multiple = |zA| vs baseline scale; severity = S/h", () => {
    const row = {
      symbol: "MSN",
      class: "STEALTH_ACCUMULATION",
      value: 0.4, // dominant S (must NOT drive the sentence multiple)
      threshold: 4,
      severity: "INFO",
      explanation: {
        z_a: 29.6,
        h: 4,
        s_pos: 12.5,
        s_neg: 0,
        dnfv_vnd: 3e7, // last bar
        window_dnfv_vnd: 1.85e9, // Σ over window
        window_min: 8,
        direction: "BUY",
        r_run: 0,
      },
    };
    const line = alertExplainLine("vi", row);
    expect(line).toMatch(/1[,.]85\s*tỷ/);
    expect(line).toMatch(/gấp ~29[,.]6/);
    expect(line).not.toMatch(/0[,.]03\s*tỷ/);
    expect(line).not.toMatch(/gấp ~0[,.]1/);
    // Classification severity from max(S+,S−)/h = 12.5/4 = 3.125 → WARN
    expect(displayMultiple(row)).toBeCloseTo(12.5 / 4, 5);
    expect(withDisplaySeverity(row).severity).toBe("WARN");
  });

  it("english Diễn giải mirrors money/price form", () => {
    const line = alertExplainLine("en", {
      symbol: "VIC",
      class: "AGGRESSIVE_ACCUMULATION",
      explanation: { z_a: 12, h: 4, dnfv_vnd: 5e9, r_run: 0.01, direction: "BUY" },
    });
    expect(line).toMatch(/^VIC:/);
    expect(line).toMatch(/net bought/);
    expect(line).toMatch(/bn VND/);
    expect(line).not.toMatch(/zA/);
  });
});
