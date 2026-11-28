/** Axis bounds that always hold the data and any limit line drawn on the same axis. */
import { niceStep } from "../modules/blotter/isChartYRange";

type Values = readonly (number | null | undefined)[];

const finite = (values: Values): number[] =>
  values.filter((v): v is number => v != null && Number.isFinite(v));

/** Round-tick maximum above max(data, limits) with headroom, for a zero-based value axis. */
export function axisMax(data: Values, limits: Values = [], headroom = 0.1): number {
  const top = finite([...data, ...limits]).reduce((m, v) => Math.max(m, v), 0);
  if (top <= 0) return 1;
  const target = top * (1 + headroom);
  const step = niceStep(target / 5);
  return Number((Math.ceil(target / step - 1e-9) * step).toPrecision(12));
}

/** A preferred [min, max] widened as far as the values need. */
export function axisSpan(values: Values, preferred: [number, number]): [number, number] {
  return finite(values).reduce<[number, number]>(
    ([lo, hi], v) => [Math.min(lo, v), Math.max(hi, v)],
    preferred,
  );
}
