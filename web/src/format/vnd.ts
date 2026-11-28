import type { Lang } from "../state/prefs";

const TY = 1_000_000_000;

/**
 * Format VND. Values ≥ 1 tỷ → compact "4.354,8 tỷ" (vi) / "4,354.8 bn" (en).
 * Smaller amounts keep full integer with locale thousands separators.
 */
export function formatVnd(n: number | string | null | undefined, lang: Lang): string {
  if (n === null || n === undefined || n === "") return "—";
  const v = typeof n === "string" ? Number(n) : n;
  if (!Number.isFinite(v)) return String(n);
  const loc = lang === "vi" ? "vi-VN" : "en-US";
  const abs = Math.abs(v);
  if (abs >= TY) {
    const ty = v / TY;
    const digits = abs >= 100 * TY ? 1 : abs >= 10 * TY ? 1 : 1;
    const body = ty.toLocaleString(loc, {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    });
    return lang === "vi" ? `${body} tỷ` : `${body} bn`;
  }
  return Math.round(v).toLocaleString(loc);
}

/**
 * Full integer VND for grid columns whose header carries "(VND)": one format for every row,
 * so rows never mix "12,1 tỷ" with "306.600.000".
 */
export function formatVndFull(n: number | string | null | undefined, lang: Lang): string {
  if (n === null || n === undefined || n === "") return "—";
  const v = typeof n === "string" ? Number(n) : n;
  if (!Number.isFinite(v)) return String(n);
  return Math.round(v).toLocaleString(lang === "vi" ? "vi-VN" : "en-US");
}
