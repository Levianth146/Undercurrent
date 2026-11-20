/** Y-range so IS below the forecast band stays visible inside the plot. */
export function isChartYRange(
  isPts: (number | null)[],
  loPts: (number | null)[],
  hiPts: (number | null)[],
): { min: number; max: number } {
  const vals: number[] = [0];
  for (const v of [...isPts, ...loPts, ...hiPts]) {
    if (v != null && Number.isFinite(v)) vals.push(v);
  }
  const lo = Math.min(...vals);
  const hi = Math.max(...vals);
  const pad = Math.max(1, (hi - lo) * 0.08);
  return { min: lo - pad, max: hi + pad };
}
