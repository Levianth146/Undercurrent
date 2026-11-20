import { describe, expect, it } from "vitest";
import { buildOverviewAlerts, rankingFromForeignData } from "./AlertsFeed";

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
