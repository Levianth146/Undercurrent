// Limit-price checks for the pre-trade ticket. The tick table is configs/market_rules.yaml
// (tickRules.ts); the ceiling and floor are the ones the API states (never derived here).

export type TickBand = { below: number | null; tick: number };

export function tickSizeFor(price: number, bands: TickBand[] | null | undefined): number | null {
  return bands?.find((b) => b.below == null || price < b.below)?.tick ?? null;
}

export type LimitCheckInput = {
  /** Raw digits (VND) or "". */
  limit: string;
  side: "BUY" | "SELL";
  /** The exchange's tick table; without it the tick is not checked. */
  ticks?: TickBand[] | null;
  ceilPx?: string | number | null;
  floorPx?: string | number | null;
  bestBid?: string | number | null;
  bestAsk?: string | number | null;
};

export type LimitCheck = {
  /** Set when the price is not on the tick grid. */
  badTick: number | null;
  /** Set when the price is above the ceiling or below the floor. */
  outsideBand: { floor: number | null; ceil: number | null } | null;
  /** Set when no visible level can fill: the best opposite price is beyond the limit. */
  blocksBook: { best: number } | null;
};

function num(v: string | number | null | undefined): number | null {
  if (v == null || v === "") return null;
  const n = Number(v);
  return Number.isFinite(n) ? n : null;
}

export function checkLimit(input: LimitCheckInput): LimitCheck {
  const out: LimitCheck = { badTick: null, outsideBand: null, blocksBook: null };
  const px = num(input.limit);
  if (px == null) return out;
  const tick = tickSizeFor(px, input.ticks);
  if (px <= 0 || (tick != null && px % tick !== 0)) out.badTick = tick;
  const ceil = num(input.ceilPx);
  const floor = num(input.floorPx);
  if ((ceil != null && px > ceil) || (floor != null && px < floor)) {
    out.outsideBand = { floor, ceil };
  }
  const best = num(input.side === "BUY" ? input.bestAsk : input.bestBid);
  if (best != null && (input.side === "BUY" ? px < best : px > best)) {
    out.blocksBook = { best };
  }
  return out;
}

export function isLimitInvalid(c: LimitCheck): boolean {
  return c.badTick != null || c.outsideBand != null;
}
