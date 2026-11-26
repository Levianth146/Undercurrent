import type { Lang } from "../state/prefs";
import { formatPct } from "./pct";
import { formatQty } from "./qty";
import { formatVnd } from "./vnd";

const PCT_CHECKS = new Set([
  "POST_TRADE_WEIGHT",
  "POST_TRADE_HHI",
  "POST_TRADE_TOP3",
  "PARTICIPATION_ADV",
]);
const VND_CHECKS = new Set(["ORDER_NOTIONAL_MAX", "CASH"]);
const QTY_CHECKS = new Set(["LOT", "SELLABLE", "LIQUIDITY_DAYS"]);

type ThrObj = { warn?: number; reject?: number };

const FLAG_VI: Record<string, string> = {
  VISIBLE_DEPTH_UNRELIABLE: "độ sâu sổ hiển thị không đáng tin",
  DATA_QUALITY: "chất lượng dữ liệu",
  STALE_BOOK: "sổ lệnh cũ",
  STALE_REGRESS: "khung đến sai thứ tự",
};
const FLAG_EN: Record<string, string> = {
  VISIBLE_DEPTH_UNRELIABLE: "visible book depth unreliable",
  DATA_QUALITY: "data quality",
  STALE_BOOK: "stale book",
  STALE_REGRESS: "out-of-order frames",
};

function humanFlag(code: string, lang: Lang): string {
  const u = code.trim().toUpperCase().replace(/\s+/g, "_");
  if (lang === "en") return FLAG_EN[u] ?? code.replace(/_/g, " ").toLowerCase();
  return FLAG_VI[u] ?? code.replace(/_/g, " ").toLowerCase();
}

function isThrObj(v: unknown): v is ThrObj {
  return !!v && typeof v === "object" && ("warn" in v || "reject" in v);
}

function boolWord(v: boolean, lang: Lang): string {
  if (lang === "en") return v ? "Yes" : "No";
  return v ? "Có" : "Không";
}

function fmtScalar(name: string, v: unknown, lang: Lang): string {
  if (v === null || v === undefined || v === "") return "—";
  if (typeof v === "boolean") return boolWord(v, lang);
  if (Array.isArray(v)) {
    if (v.length === 0) return "—";
    return v.map((x) => humanFlag(String(x), lang)).join("; ");
  }
  if (typeof v === "string") {
    const s = v.trim();
    if (s.toLowerCase() === "none allowed") {
      return lang === "en" ? "none allowed" : "không cho phép";
    }
    return humanFlag(s, lang);
  }
  const n = typeof v === "number" ? v : Number(v);
  if (!Number.isFinite(n)) return String(v);
  if (PCT_CHECKS.has(name)) return formatPct(n, lang, { asFraction: true });
  if (VND_CHECKS.has(name)) return formatVnd(n, lang);
  if (name === "LIQUIDITY_DAYS") {
    const loc = lang === "vi" ? "vi-VN" : "en-US";
    return n.toLocaleString(loc, { maximumFractionDigits: 2 });
  }
  if (QTY_CHECKS.has(name) || Number.isInteger(n)) return formatQty(n, lang);
  if (Math.abs(n) >= 1000) return formatVnd(n, lang);
  const loc = lang === "vi" ? "vi-VN" : "en-US";
  return n.toLocaleString(loc, { maximumFractionDigits: 4 });
}

/** Format gate measured value for the checks grid (never a raw boolean for AG Grid). */
export function formatMeasured(
  name: string,
  measured: unknown,
  lang: Lang,
): string {
  return fmtScalar(name, measured, lang);
}

/** Format warn/reject threshold object or scalar. */
export function formatThreshold(
  name: string,
  threshold: unknown,
  lang: Lang,
): string {
  if (threshold === null || threshold === undefined || threshold === "") return "—";
  if (typeof threshold === "boolean") return boolWord(threshold, lang);
  if (typeof threshold === "string") {
    const s = threshold.trim();
    if (s.toLowerCase() === "none allowed") {
      return lang === "en" ? "none allowed" : "không cho phép";
    }
    return s;
  }
  if (isThrObj(threshold)) {
    const w = threshold.warn;
    const r = threshold.reject;
    const fw = w == null ? "—" : fmtScalar(name, w, lang);
    const fr = r == null ? "—" : fmtScalar(name, r, lang);
    return lang === "en" ? `warn ${fw} / reject ${fr}` : `cảnh báo ${fw} / từ chối ${fr}`;
  }
  return fmtScalar(name, threshold, lang);
}
