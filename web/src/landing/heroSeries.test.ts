import { describe, expect, it } from "vitest";
import { barPaths, linePath, toValue } from "./heroSeries";

describe("hero mini view geometry", () => {
  it("keeps a missing value missing", () => {
    expect(toValue(null)).toBeNull();
    expect(toValue("")).toBeNull();
    expect(toValue("-2.5")).toBe(-2.5);
    expect(toValue(0)).toBe(0);
  });

  it("draws no bar for a missing minute, buys above and sells below the axis", () => {
    // 4 slots over width 40, height 20 → mid 10; |max| = 4 spans 10 px
    const { up, down } = barPaths([4, null, -2, 0], 40, 20);
    expect(up).toBe("M1 10V0H9V10Z");
    expect(down).toBe("M21 10V15H29V10Z");
  });

  it("breaks the line over a gap and places the threshold on the same scale", () => {
    // width 30, height 10, max = max(10, threshold 5) = 10
    const { d, thresholdY } = linePath([0, 10, null, 5], 30, 10, 5);
    expect(d).toBe("M0 10L10 0M30 5");
    expect(thresholdY).toBe(5);
  });
});
