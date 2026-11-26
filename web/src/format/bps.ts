import type { Lang } from "../state/prefs";

/** Format basis points with locale decimal separator (vi: 22,22). */
export function formatBps(
  n: number | string | null | undefined,
  lang: Lang = "vi",
): string {
  if (n === null || n === undefined || n === "") return "—";
  const v = typeof n === "string" ? Number(n) : n;
  if (!Number.isFinite(v)) return String(n);
  const loc = lang === "vi" ? "vi-VN" : "en-US";
  return v.toLocaleString(loc, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}
