import type { Lang } from "../state/prefs";

const LOT = 100;

/** Digits only, regrouped with the locale thousands separator (vi "." / en ","). */
export function groupDigits(raw: string, lang: Lang): string {
  const digits = raw.replace(/\D/g, "").replace(/^0+(?=\d)/, "");
  if (!digits) return "";
  const sep = lang === "en" ? "," : ".";
  return digits.replace(/\B(?=(\d{3})+(?!\d))/g, sep);
}

export function parseIntInput(raw: string): number | null {
  const digits = raw.replace(/\D/g, "");
  return digits ? Number(digits) : null;
}

/** vi: "0,10" → 0.1 ; en: "0.10" → 0.1 */
export function parseDecimalInput(raw: string, lang: Lang): number | null {
  const s = raw.trim();
  const norm = lang === "en" ? s.replace(/,/g, "") : s.replace(/\./g, "").replace(",", ".");
  if (!/^\d*\.?\d+$/.test(norm)) return null;
  return Number(norm);
}

export function formatDecimalInput(n: number, lang: Lang, digits = 2): string {
  return n.toLocaleString(lang === "en" ? "en-US" : "vi-VN", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
    useGrouping: false,
  });
}

/** FORMULAS §C1 — Q = ⌊notional / (P_ref · lot)⌋ · lot (display hint only). */
export function deriveQty(notional: number | null, pRef: number | null): number | null {
  if (notional == null || pRef == null || !(pRef > 0)) return null;
  return Math.floor(notional / (pRef * LOT)) * LOT;
}

export function deriveNotional(qty: number | null, pRef: number | null): number | null {
  if (qty == null || pRef == null || !(pRef > 0)) return null;
  return qty * pRef;
}

export function isLotMultiple(qty: number | null): boolean {
  return qty != null && qty > 0 && qty % LOT === 0;
}
