/** Map API foreign 1m points → ECharts series tuples (shared with vitest). */

export type ForeignSeriesPt = {
  ts?: string;
  foreign_net?: number | string | null;
  s_pos?: number | string | null;
  s_neg?: number | string | null;
  alert?: boolean;
};

function toMs(ts?: string): number {
  return ts ? Date.parse(String(ts)) : NaN;
}

function num(v: number | string | null | undefined): number | null {
  if (v == null || v === "") return null;
  const n = typeof v === "number" ? v : Number(v);
  return Number.isFinite(n) ? n : null;
}

export function mapForeignSeriesPoints(points: ForeignSeriesPt[]) {
  const net: [number, number][] = [];
  const sPos: [number, number | null][] = [];
  const sNeg: [number, number | null][] = [];
  const alertPts: [number, number][] = [];
  for (const p of points) {
    const ms = toMs(p.ts);
    if (!Number.isFinite(ms)) continue;
    const netV = num(p.foreign_net) ?? 0;
    net.push([ms, netV]);
    sPos.push([ms, num(p.s_pos)]);
    sNeg.push([ms, num(p.s_neg)]);
    if (p.alert) alertPts.push([ms, netV]);
  }
  return { net, sPos, sNeg, alertPts };
}

/** HOSE continuous session bounds (Asia/Ho_Chi_Minh wall clock). */
export function sessionTimeBounds(date: string): { min: number; max: number } {
  const day = date || "2026-11-19";
  return {
    min: Date.parse(`${day}T09:00:00+07:00`),
    max: Date.parse(`${day}T14:45:00+07:00`),
  };
}
