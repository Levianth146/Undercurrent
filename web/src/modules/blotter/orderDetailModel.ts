/** Pure helpers for OrderDetail — forecast from attached pretrade, fee from fills. */

export type FillRow = {
  ts?: string;
  qty?: number;
  px?: string | number;
  fee_vnd?: string | number;
};

export type TcaBlob = Record<string, unknown> | null | undefined;
export type PretradeBlob = Record<string, unknown> | null | undefined;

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
};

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
  let running = 0;
  for (const f of fills) {
    running += f.qty || 0;
    cum.push(running);
  }
  const isBps = num(tca?.IS_bps ?? tca?.is_bps ?? tca?.realized_bps);
  const refused =
    num(tca?.refused_qty) ??
    num(tca?.phantom_refused_qty) ??
    num(tca?.refused_cancel_qty);
  const feeFromTca = num(tca?.fee_vnd ?? tca?.Fee_vnd);
  const fee = sumFillFees(fills) ?? feeFromTca;
  return {
    is_bps: isBps,
    fee_vnd: fee,
    refused_qty: refused,
    refused_reason: (tca?.refused_reason as string | null | undefined) ?? null,
    forecast_bps: resolveForecastBps(pretrade, tca),
    realized_bps: isBps,
    arrival_px: num(tca?.P_arr ?? tca?.p_arr),
    avg_px: num(tca?.P_exec ?? tca?.p_exec),
    fills,
    cum_qty: cum,
  };
}
