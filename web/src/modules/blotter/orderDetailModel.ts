/** Pure helpers for OrderDetail — forecast from attached pretrade, fee from fills. */

export type FillRow = {
  ts?: string;
  qty?: number;
  px?: string | number;
  fee_vnd?: string | number;
};

export type TcaBlob = Record<string, unknown> | null | undefined;
export type PretradeBlob = Record<string, unknown> | null | undefined;

/** ECharts time-axis point: [epoch_ms, value]. */
export type TimePoint = [number, number];

export type OrderDetailModel = {
  is_bps: number | null;
  fee_vnd: number | null;
  refused_qty: number | null;
  refused_reason: string | null;
  forecast_bps: [number, number] | null;
  realized_bps: number | null;
  arrival_px: number | null;
  avg_px: number | null;
  fills: FillRow[];
  cum_qty: number[];
  /** Per-fill qty bars on time axis. */
  fill_qty_series: TimePoint[];
  /** Cumulative filled qty on time axis (last point = total filled). */
  cum_qty_series: TimePoint[];
  /** Per-fill price on right (price) axis. */
  fill_px_series: TimePoint[];
};

export function fillTsMs(ts: string | undefined): number | null {
  if (!ts) return null;
  const ms = Date.parse(ts);
  return Number.isFinite(ms) ? ms : null;
}

function num(v: unknown): number | null {
  if (v === null || v === undefined || v === "") return null;
  const n = typeof v === "number" ? v : Number(v);
  return Number.isFinite(n) ? n : null;
}

function pairBps(v: unknown): [number, number] | null {
  if (!Array.isArray(v) || v.length < 2) return null;
  const a = num(v[0]);
  const b = num(v[1]);
  if (a == null || b == null) return null;
  return [a, b];
}

/** Prefer attached pretrade impact_bps; ignore all-zero TCA forecast placeholder. */
export function resolveForecastBps(
  pretrade: PretradeBlob,
  tca: TcaBlob,
): [number, number] | null {
  const fromPre = pairBps(pretrade?.impact_bps);
  if (fromPre) return fromPre;
  const fromTca = pairBps(tca?.forecast_impact_bps ?? tca?.forecast_bps);
  if (!fromTca) return null;
  if (fromTca[0] === 0 && fromTca[1] === 0) return null;
  return fromTca;
}

export function sumFillFees(fills: FillRow[]): number | null {
  if (!fills.length) return null;
  let s = 0;
  let any = false;
  for (const f of fills) {
    const fee = num(f.fee_vnd);
    if (fee != null) {
      s += fee;
      any = true;
    }
  }
  return any ? s : null;
}

export function buildOrderDetailModel(
  fills: FillRow[],
  tca: TcaBlob,
  pretrade: PretradeBlob,
): OrderDetailModel {
  const cum: number[] = [];
  const fill_qty_series: TimePoint[] = [];
  const cum_qty_series: TimePoint[] = [];
  const fill_px_series: TimePoint[] = [];
  let running = 0;
  for (const f of fills) {
    const ms = fillTsMs(f.ts);
    const q = f.qty || 0;
    running += q;
    cum.push(running);
    if (ms == null) continue;
    fill_qty_series.push([ms, q]);
    cum_qty_series.push([ms, running]);
    const px = num(f.px);
    if (px != null) fill_px_series.push([ms, px]);
  }
  const isBps = num(tca?.IS_bps ?? tca?.is_bps ?? tca?.realized_bps);
  const refused =
    num(tca?.refused_qty) ??
    num(tca?.phantom_refused_qty) ??
    num(tca?.refused_cancel_qty) ??
    num(tca?.rejected_qty);
  const feeFromTca = num(tca?.fee_vnd ?? tca?.Fee_vnd);
  const fee = sumFillFees(fills) ?? feeFromTca;
  let refused_reason =
    (tca?.refused_reason as string | null | undefined) ??
    (tca?.refuse_reason as string | null | undefined) ??
    null;
  if (!refused_reason && refused != null && refused > 0) {
    // Canonical code; UI maps via i18n key alert.PHANTOM_REFUSED
    refused_reason = "PHANTOM_REFUSED";
  }
  return {
    is_bps: isBps,
    fee_vnd: fee,
    refused_qty: refused,
    refused_reason,
    forecast_bps: resolveForecastBps(pretrade, tca),
    realized_bps: isBps,
    arrival_px: num(tca?.P_arr ?? tca?.p_arr),
    avg_px: num(tca?.P_exec ?? tca?.p_exec),
    fills,
    cum_qty: cum,
    fill_qty_series,
    cum_qty_series,
    fill_px_series,
  };
}
