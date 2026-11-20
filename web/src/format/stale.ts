/** LIVE stale when data_as_of older than 60s. REPLAY never LIVE-stale. */
export function isLiveStale(
  mode: string | undefined,
  dataAsOf: string | null | undefined,
  nowMs: number = Date.now(),
): boolean {
  if ((mode || "").toUpperCase() !== "LIVE") return false;
  if (!dataAsOf) return false;
  const t = Date.parse(dataAsOf);
  if (Number.isNaN(t)) return false;
  return nowMs - t > 60_000;
}
