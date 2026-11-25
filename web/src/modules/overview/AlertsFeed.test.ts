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

describe("alertExplainLine (r19a9 B/D)", () => {
  it("cuts severity at 1× / 3× / 10× threshold", () => {
    expect(severityFromMultiple(1)).toBe("INFO");
    expect(severityFromMultiple(2.9)).toBe("INFO");
    expect(severityFromMultiple(3)).toBe("WARN");
    expect(severityFromMultiple(9.9)).toBe("WARN");
    expect(severityFromMultiple(10)).toBe("ALERT");
  });

  it("VPB row: exact vi (verb from amount; labelled CUSUM)", () => {
    const line = alertExplainLine("vi", {
      symbol: "VPB",
      class: "AGGRESSIVE_ACCUMULATION",
      explanation: {
        z_a: 8.07,
        h: 4,
        s_pos: 8.07,
        s_neg: 73.54,
        window_dnfv_vnd: -3.68e9,
        window_min: 25,
        r_run: 0.01,
      },
    });
    expect(line).toBe(
      "VPB: khối ngoại bán ròng 3,68 tỷ trong 25 phút qua; CUSUM 8,1 (ngưỡng 4)",
    );
  });

  it("BID row: exact vi with opposite session net", () => {
    const line = alertExplainLine("vi", {
      symbol: "BID",
      class: "AGGRESSIVE_ACCUMULATION",
      session_nfv_vnd: -4.95e9,
      explanation: {
        h: 4,
        s_pos: 46.23,
        s_neg: 0,
        window_dnfv_vnd: 1.62e9,
        window_min: 37,
      },
    });
    expect(line).toBe(
      "BID: khối ngoại mua ròng 1,62 tỷ trong 37 phút qua; CUSUM 46,2 (ngưỡng 4); " +
        "cả phiên đến lúc này bán ròng 4,95 tỷ",
    );
  });

  it("HDB row: exact vi (amount verb bán despite ACCUMULATION label)", () => {
    const line = alertExplainLine("vi", {
      symbol: "HDB",
      class: "STEALTH_ACCUMULATION",
      explanation: {
        h: 4,
        s_pos: 6,
        s_neg: 0,
        window_dnfv_vnd: -1.2e9,
        window_min: 15,
      },
    });
    expect(line).toBe(
      "HDB: khối ngoại bán ròng 1,2 tỷ trong 15 phút qua; CUSUM 6 (ngưỡng 4)",
    );
  });

  it("classification severity from S/h", () => {
    const row = {
      symbol: "MSN",
      class: "STEALTH_ACCUMULATION",
      value: 0.4,
      threshold: 4,
      severity: "INFO",
      explanation: {
        z_a: 29.6,
        h: 4,
        s_pos: 12.5,
        s_neg: 0,
        window_dnfv_vnd: 1.85e9,
        window_min: 8,
      },
    };
    expect(displayMultiple(row)).toBeCloseTo(12.5 / 4, 5);
    expect(withDisplaySeverity(row).severity).toBe("WARN");
  });

  it("severity uses labelled-side CUSUM (not max S±)", () => {
    const vpbLike = {
      symbol: "VPB",
      class: "AGGRESSIVE_ACCUMULATION",
      threshold: 4,
      explanation: { h: 4, s_pos: 8.07, s_neg: 73.54 },
    };
    const fptLike = {
      symbol: "FPT",
      class: "STEALTH_ACCUMULATION",
      threshold: 4,
      explanation: { h: 4, s_pos: 21.7, s_neg: 0 },
    };
    // Labelled S+ 8.07 → m≈2.0 → INFO; must NOT use S− 73 → ALERT
    expect(displayMultiple(vpbLike)).toBeCloseTo(8.07 / 4, 5);
    expect(withDisplaySeverity(vpbLike).severity).toBe("INFO");
    // FPT S+ 21.7 → m≈5.4 → WARN (stronger than VPB labelled side)
    expect(displayMultiple(fptLike)).toBeCloseTo(21.7 / 4, 5);
    expect(withDisplaySeverity(fptLike).severity).toBe("WARN");
  });
});
