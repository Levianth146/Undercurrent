import { describe, expect, it } from "vitest";
import {
  alertExplainFromApi,
  buildOverviewAlerts,
  displayMultiple,
  severityFromMultiple,
  withDisplaySeverity,
} from "./AlertsFeed";

describe("buildOverviewAlerts", () => {
  it("keeps Module A open_alerts and B PULL/WALL only", () => {
    const rows = buildOverviewAlerts(
      {
        ranking: [
          {
            symbol: "VIC",
            session_nfv_vnd: 1e9,
            open_alerts: [
              {
                alert_type: "STEALTH_ACCUMULATION",
                severity: "INFO",
                explain_vi: "VIC: khối ngoại mua ròng 1 tỷ trong 3 phút qua",
                explain_en: "VIC: foreign net bought 1bn VND over the last 3 min",
              },
            ],
          },
        ],
      },
      {
        alerts: [
          { alert_type: "SWEEP", symbol: "VIC", severity: "INFO" },
          {
            alert_type: "PULL",
            symbol: "VIC",
            severity: "WARN",
            ts: "2026-11-19T10:00:00+07:00",
            explain_vi: "VIC: rút 1.000 cp (sổ lệnh)",
          },
        ],
      },
    );
    expect(rows.some((r) => r.alert_type === "STEALTH_ACCUMULATION")).toBe(true);
    expect(rows.every((r) => r.alert_type !== "SWEEP")).toBe(true);
    expect(rows.some((r) => r.alert_type === "PULL")).toBe(true);
    expect(rows.find((r) => r.symbol === "VIC" && r.module === "A")?.explain_vi).toContain(
      "mua ròng",
    );
  });
});

describe("severity + API explain passthrough", () => {
  it("cuts severity at 1× / 3× / 10× threshold", () => {
    expect(severityFromMultiple(1)).toBe("INFO");
    expect(severityFromMultiple(2.9)).toBe("INFO");
    expect(severityFromMultiple(3)).toBe("WARN");
    expect(severityFromMultiple(9.9)).toBe("WARN");
    expect(severityFromMultiple(10)).toBe("ALERT");
  });

  it("uses explain_vi / explain_en from API (no client rebuild)", () => {
    const row = {
      symbol: "MSN",
      class: "AGGRESSIVE_DISTRIBUTION",
      explain_vi: "MSN: lực mua của khối ngoại giảm so với nhịp thường (vẫn mua ròng 1,74 tỷ trong 6 phút qua)",
      explain_en: "MSN: foreign buying pressure eased (still net bought 1.74bn VND over the last 6 min)",
    };
    expect(alertExplainFromApi("vi", row)).toContain("lực mua");
    expect(alertExplainFromApi("vi", row)).toContain("6 phút");
    expect(alertExplainFromApi("en", row)).toContain("buying pressure");
    expect(alertExplainFromApi("vi", { symbol: "X" })).toBe("—");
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
      explanation: { h: 4, s_pos: 12.5, s_neg: 0 },
    };
    // Labelled S+ 8.07 → m≈2.0 → INFO; must NOT use S− 73 → ALERT
    expect(withDisplaySeverity(vpbLike).severity).toBe("INFO");
    expect(withDisplaySeverity(fptLike).severity).toBe("WARN");
  });
});
