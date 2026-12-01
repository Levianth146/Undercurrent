import { describe, expect, it } from "vitest";
import { checkLimit, isLimitInvalid, tickSizeFor } from "./limitCheck";

/** configs/market_rules.yaml tick_size.HOSE */
const HOSE = [
  { below: 10_000, tick: 10 },
  { below: 50_000, tick: 50 },
  { below: null, tick: 100 },
];

/** VIC 2026-11-26 13:30 as the API states it. */
const VIC = {
  ticks: HOSE,
  ceilPx: "262500.00",
  floorPx: "228300.00",
  bestBid: "240000.00",
  bestAsk: "240600.00",
};

describe("tickSizeFor", () => {
  it.each([
    [9_990, 10],
    [10_000, 50],
    [49_950, 50],
    [50_000, 100],
  ])("HOSE %d → %d", (px, tick) => {
    expect(tickSizeFor(px, HOSE)).toBe(tick);
  });
  it("is unknown without a tick table", () => {
    expect(tickSizeFor(10_000, undefined)).toBeNull();
  });
});

describe("checkLimit", () => {
  it("says nothing without a limit", () => {
    expect(checkLimit({ ...VIC, limit: "", side: "SELL" })).toEqual({
      badTick: null,
      outsideBand: null,
      blocksBook: null,
    });
  });
  it("SELL 20,000,000,000 is on tick, above the ceiling, and blocks the whole book", () => {
    const c = checkLimit({ ...VIC, limit: "20000000000", side: "SELL" });
    expect(c.badTick).toBeNull();
    expect(c.outsideBand).toEqual({ floor: 228_300, ceil: 262_500 });
    expect(c.blocksBook).toEqual({ best: 240_000 });
    expect(isLimitInvalid(c)).toBe(true);
  });
  it("flags an off-tick price", () => {
    const c = checkLimit({ ...VIC, limit: "240050", side: "BUY" });
    expect(c.badTick).toBe(100);
    expect(isLimitInvalid(c)).toBe(true);
  });
  it("BUY below the best ask only warns", () => {
    const c = checkLimit({ ...VIC, limit: "240500", side: "BUY" });
    expect(c.blocksBook).toEqual({ best: 240_600 });
    expect(isLimitInvalid(c)).toBe(false);
  });
  it.each([
    ["BUY", "240600"],
    ["SELL", "240000"],
  ] as const)("%s at the best opposite price does not warn", (side, limit) => {
    expect(checkLimit({ ...VIC, limit, side }).blocksBook).toBeNull();
  });
  it("accepts the ceiling and floor themselves, and skips the band when the API has none", () => {
    expect(checkLimit({ ...VIC, limit: "262500", side: "BUY" }).outsideBand).toBeNull();
    expect(checkLimit({ ...VIC, limit: "228300", side: "SELL" }).outsideBand).toBeNull();
    const noBand = { ...VIC, ceilPx: null, floorPx: null };
    expect(checkLimit({ ...noBand, limit: "20000000000", side: "SELL" }).outsideBand).toBeNull();
  });
});
