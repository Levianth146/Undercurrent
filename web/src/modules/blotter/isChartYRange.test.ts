import { describe, expect, it } from "vitest";
import { isChartYRange } from "./isChartYRange";

describe("isChartYRange", () => {
  it("includes IS below the forecast band (14.01 vs [16.18, 30.35])", () => {
    const { min, max } = isChartYRange([14.01], [16.18], [30.35]);
    expect(min).toBeLessThanOrEqual(0);
    expect(min).toBeLessThanOrEqual(14.01);
    expect(max).toBeGreaterThanOrEqual(30.35);
    expect(14.01).toBeGreaterThanOrEqual(min);
    expect(14.01).toBeLessThanOrEqual(max);
  });

  it("pads above band_hi", () => {
    const { max } = isChartYRange([20], [16], [30]);
    expect(max).toBeGreaterThan(30);
  });
});
