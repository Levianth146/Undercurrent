import { describe, expect, it } from "vitest";
import { axisMax, axisSpan } from "./axisRange";

describe("axis ranges include all data and limit lines", () => {
  it("puts the max above both the data and the cap, on a round tick", () => {
    // weights below the 30% cap: the cap drives the max (0.30 × 1.1 = 0.33 → 0.35)
    expect(axisMax([0.229, 0.006], [0.2, 0.3])).toBeCloseTo(0.35, 10);
    // a holding above every cap must not be clipped (0.52 × 1.1 = 0.572 → 0.6)
    expect(axisMax([0.52, null, undefined], [0.2, 0.3])).toBeCloseTo(0.6, 10);
  });

  it("never returns a max below the largest value", () => {
    for (const v of [0.001, 0.4, 0.41, 7, 49.9, 50, 51, 1234]) {
      expect(axisMax([v])).toBeGreaterThan(v);
    }
  });

  it("widens a default span to hold every x value", () => {
    expect(axisSpan([2, 5, 20], [1, 50])).toEqual([1, 50]);
    expect(axisSpan([0.4, 62.5], [1, 50])).toEqual([0.4, 62.5]);
    expect(axisSpan([Number.NaN], [1, 50])).toEqual([1, 50]);
  });
});
