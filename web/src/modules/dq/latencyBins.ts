type Row = { lo_ms?: number; hi_ms?: number; n?: number };

/**
 * Histogram bars up to ``cutoffMs``; everything slower is summed into one open "≥x" bar, so a
 * long tail cannot squash the chart and no observation disappears from it.
 */
export function latencyBins(rows: Row[], cutoffMs: number | undefined) {
  const within = (r: Row) => cutoffMs == null || Number(r.hi_ms ?? r.lo_ms ?? 0) <= cutoffMs;
  const bins = rows.filter(within).map((r) => ({ label: `${r.lo_ms ?? 0}`, n: r.n ?? 0 }));
  const tail = rows.filter((r) => !within(r));
  if (tail.length) {
    bins.push({
      label: `≥${tail[0]!.lo_ms ?? 0}`,
      n: tail.reduce((sum, r) => sum + (r.n ?? 0), 0),
    });
  }
  return bins;
}
