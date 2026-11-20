/** Price in VND with locale thousands separators (2 dp when fractional). */
export function formatPrice(
  n: number | string | null | undefined,
  lang: "vi" | "en" = "vi",
): string {
  if (n === null || n === undefined || n === "") return "—";
  const v = typeof n === "string" ? Number(n) : n;
  if (!Number.isFinite(v)) return String(n);
  const locale = lang === "en" ? "en-US" : "vi-VN";
  const frac = Number.isInteger(v) ? 0 : 2;
  return new Intl.NumberFormat(locale, {
    maximumFractionDigits: frac,
    minimumFractionDigits: frac,
  }).format(v);
}
