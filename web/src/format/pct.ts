import type { Lang } from "../state/prefs";

/** Fraction (0–1) or already-percent → display with locale decimal separator. */
export function formatPct(
  n: number | string | null | undefined,
  lang: Lang = "vi",
  opts?: { asFraction?: boolean; digits?: number },
): string {
  if (n === null || n === undefined || n === "") return "—";
  const v = typeof n === "string" ? Number(n) : n;
  if (!Number.isFinite(v)) return String(n);
  const asFraction = opts?.asFraction ?? Math.abs(v) <= 1.5;
  const pct = asFraction ? v * 100 : v;
  const digits = opts?.digits ?? 2;
  const loc = lang === "vi" ? "vi-VN" : "en-US";
  return `${pct.toLocaleString(loc, {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })}%`;
}
