/** Pixel geometry for the landing mini view. Draws API values; derives no metric. */

export function toValue(v: number | string | null | undefined): number | null {
  if (v == null || v === "") return null;
  const n = Number(v);
  return Number.isFinite(n) ? n : null;
}

const px = (n: number) => String(Math.round(n * 100) / 100);

/** Signed bars around a mid axis. A missing or zero minute draws nothing. */
export function barPaths(values: (number | null)[], width: number, height: number) {
  const mid = height / 2;
  const slot = width / Math.max(values.length, 1);
  const max = values.reduce<number>((m, v) => Math.max(m, Math.abs(v ?? 0)), 0) || 1;
  let up = "";
  let down = "";
  values.forEach((v, i) => {
    if (!v) return;
    const x0 = i * slot + slot * 0.1;
    const x1 = (i + 1) * slot - slot * 0.1;
    const y = mid - (v / max) * mid;
    const d = `M${px(x0)} ${px(mid)}V${px(y)}H${px(x1)}V${px(mid)}Z`;
    if (v > 0) up += d;
    else down += d;
  });
  return { up, down };
}

/** Non-negative series as a polyline with gaps left open, plus an optional threshold. */
export function linePath(
  values: (number | null)[],
  width: number,
  height: number,
  threshold?: number,
) {
  const max = values.reduce<number>((m, v) => Math.max(m, v ?? 0), threshold ?? 0) || 1;
  const step = values.length > 1 ? width / (values.length - 1) : 0;
  const y = (v: number) => height - (v / max) * height;
  let d = "";
  let pen = false;
  values.forEach((v, i) => {
    if (v == null) {
      pen = false;
      return;
    }
    d += `${pen ? "L" : "M"}${px(i * step)} ${px(y(v))}`;
    pen = true;
  });
  return { d, thresholdY: threshold == null ? null : y(threshold) };
}
