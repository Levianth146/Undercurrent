import { describe, expect, it } from "vitest";
import { mapForeignSeriesPoints, sessionTimeBounds } from "./foreignSeries";

describe("foreign series chart mapping", () => {
  it("keeps non-empty series for SSI-like fixture payload", () => {
    const pts = Array.from({ length: 200 }, (_, i) => {
      const mins = 9 * 60 + 16 + i;
      const h = Math.floor(mins / 60);
      const m = mins % 60;
      if (h > 14 || (h === 14 && m > 45)) return null;
      if (h === 12 || (h === 11 && m > 30)) return null;
      return {
        ts: `2026-11-19T${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:00+07:00`,
        foreign_net: (i % 17) * 1e7,
        s_pos: i * 0.05,
        s_neg: Math.max(0, i - 100) * 0.02,
        alert: i % 25 === 0,
      };
    }).filter(Boolean) as {
      ts: string;
      foreign_net: number;
      s_pos: number;
      s_neg: number;
      alert: boolean;
    }[];
    const { net, sPos } = mapForeignSeriesPoints(pts);
    expect(net.length).toBeGreaterThan(50);
    expect(sPos.length).toBeGreaterThan(50);
    expect(net.some(([, v]) => v !== 0)).toBe(true);
  });

  it("coerces string metric values from normalize_tree", () => {
    const { net, sPos } = mapForeignSeriesPoints([
      {
        ts: "2026-11-19T10:00:00+07:00",
        foreign_net: "-25415000",
        s_pos: "0",
        s_neg: "12.5",
      },
    ]);
    expect(net).toEqual([[Date.parse("2026-11-19T10:00:00+07:00"), -25415000]]);
    expect(sPos[0][1]).toBe(0);
  });

  it("session bounds cover 09:00–14:45 +07", () => {
    const b = sessionTimeBounds("2026-11-19");
    expect(b.max - b.min).toBe(5 * 60 * 60 * 1000 + 45 * 60 * 1000);
  });
});
