/** Round a step to 1 / 2 / 5 × 10^n for clean axis ticks. */
export function niceStep(raw: number): number {
  if (!Number.isFinite(raw) || raw <= 0) return 1;
  const exp = Math.floor(Math.log10(raw));
  const base = Math.pow(10, exp);
  const err = raw / base;
  let nice: number;
  if (err <= 1.5) nice = 1;
  else if (err <= 3) nice = 2;
  else if (err <= 7) nice = 5;
  else nice = 10;
  return nice * base;
}

/** Format bps tick: integers or one decimal — never float noise. */
export function formatBpsTick(v: number): string {
  if (!Number.isFinite(v)) return "";
  const r = Math.round(v * 10) / 10;
  if (Math.abs(r - Math.round(r)) < 1e-9) return String(Math.round(r));
  return r.toFixed(1);
}

/** Y-range so IS below the forecast band stays visible; nice min/max/interval. */
export function isChartYRange(
  isPts: (number | null)[],
  loPts: (number | null)[],
  hiPts: (number | null)[],
): { min: number; max: number; interval: number } {
  const vals: number[] = [0];
  for (const v of [...isPts, ...loPts, ...hiPts]) {
    if (v != null && Number.isFinite(v)) vals.push(v);
  }
  const lo = Math.min(...vals);
  const hi = Math.max(...vals);
  const pad = Math.max(1, (hi - lo) * 0.08);
  const rawMin = lo - pad;
  const rawMax = hi + pad;
  const span = Math.max(rawMax - rawMin, 1);
  const interval = niceStep(span / 5);
  const min = Math.floor(rawMin / interval) * interval;
  const max = Math.ceil(rawMax / interval) * interval;
  return { min, max, interval };
}
