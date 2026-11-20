import { describe, expect, it } from "vitest";
import { formatBpsTick, isChartYRange, niceStep } from "./isChartYRange";

describe("isChartYRange", () => {
  it("includes IS below the forecast band (14.01 vs [16.18, 30.35])", () => {
    const { min, max } = isChartYRange([14.01], [16.18], [30.35]);
    expect(min).toBeLessThanOrEqual(0);
    expect(min).toBeLessThanOrEqual(14.01);
    expect(max).toBeGreaterThanOrEqual(30.35);
    expect(14.01).toBeGreaterThanOrEqual(min);
    expect(14.01).toBeLessThanOrEqual(max);
  });

  it("pads above band_hi with nice ticks", () => {
    const { max, interval } = isChartYRange([20], [16], [30]);
    expect(max).toBeGreaterThan(30);
    expect(interval).toBeGreaterThan(0);
    expect(max % interval).toBeCloseTo(0, 8);
  });
});

describe("formatBpsTick", () => {
  it("avoids float artefacts", () => {
    expect(formatBpsTick(32.778)).toBe("32.8");
    expect(formatBpsTick(0.0000004)).toBe("0");
    expect(formatBpsTick(30)).toBe("30");
    expect(formatBpsTick(16.18)).toBe("16.2");
  });
});

describe("niceStep", () => {
  it("picks 1/2/5×10^n", () => {
    expect(niceStep(3)).toBe(2);
    expect(niceStep(8)).toBe(10);
    expect(niceStep(0.4)).toBe(0.5);
  });
});
