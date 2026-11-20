import type { Lang } from "../state/prefs";

/** Share quantity with locale thousands separators (no decimals). */
export function formatQty(
  n: number | string | null | undefined,
  lang: Lang = "vi",
): string {
  if (n === null || n === undefined || n === "") return "—";
  const v = typeof n === "string" ? Number(n) : n;
  if (!Number.isFinite(v)) return String(n);
  const loc = lang === "vi" ? "vi-VN" : "en-US";
  return Math.round(v).toLocaleString(loc);
}
