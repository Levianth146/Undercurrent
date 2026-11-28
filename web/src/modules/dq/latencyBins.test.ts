import { describe, expect, it } from "vitest";
import { latencyBins } from "./latencyBins";

describe("latency histogram", () => {
  const rows = [
    { lo_ms: 0, n: 5 },
    { lo_ms: 100, n: 40 },
    { lo_ms: 400, n: 9 },
    { lo_ms: 700, n: 3 },
    { lo_ms: 5000, n: 2 },
  ];

  it("keeps every observation: the tail beyond the cut-off is one open bin", () => {
    const bins = latencyBins(rows, 500);
    expect(bins).toEqual([
      { label: "0", n: 5 },
      { label: "100", n: 40 },
      { label: "400", n: 9 },
      { label: "≥700", n: 5 },
    ]);
    expect(bins.reduce((s, b) => s + b.n, 0)).toBe(59);
  });

  it("has no open bin when nothing is beyond the cut-off or there is no cut-off", () => {
    expect(latencyBins(rows, 6000).map((b) => b.label)).toEqual(["0", "100", "400", "700", "5000"]);
    expect(latencyBins(rows, undefined)).toHaveLength(5);
  });
});
