/** One-line “Chi tiết” for book events (PULL / REPRICE / SWEEP / …). */

import type { Lang } from "../../state/prefs";
import { formatPrice } from "../../format/price";
import { formatQty } from "../../format/qty";

function parseDetails(raw: unknown): Record<string, unknown> {
  if (!raw) return {};
  if (typeof raw === "string") {
    try {
      const v = JSON.parse(raw) as unknown;
      return typeof v === "object" && v && !Array.isArray(v) ? (v as Record<string, unknown>) : {};
    } catch {
      return {};
    }
  }
  if (typeof raw === "object" && !Array.isArray(raw)) return raw as Record<string, unknown>;
  return {};
}

export function bookEventDetailLine(
  lang: Lang,
  row: {
    kind?: unknown;
    side?: unknown;
    price?: unknown;
    px?: unknown;
    qty?: unknown;
    details?: unknown;
  },
): string {
  const kind = String(row.kind || "").toUpperCase();
  const det = parseDetails(row.details);
  const px = row.price ?? row.px ?? det.price;
  const atTouch = Boolean(det.at_touch);
  const side = String(row.side || det.side || "").toUpperCase();

  if (kind === "PULL") {
    const nc = Number(det.net_cancel ?? row.qty ?? 0);
    const q = formatQty(nc, lang);
    if (lang === "en") {
      return atTouch
        ? `net pull ${q} sh · at best`
        : `net pull ${q} sh`;
    }
    return atTouch ? `rút ròng ${q} cp · tại giá tốt nhất` : `rút ròng ${q} cp`;
  }

  if (kind === "REPRICE") {
    const moved = Number(det.moved_qty ?? det.net_cancel ?? row.qty ?? 0);
    const dest = det.new_price ?? px;
    const q = formatQty(moved, lang);
    const p = formatPrice(dest as string | number | null | undefined, lang);
    // ASK moves down / BID moves up — «dời N cp lên/xuống P»
    if (lang === "en") {
      const verbEn =
        side === "ASK" ? "moved down to" : side === "BID" ? "moved up to" : "moved to";
      return `${verbEn} ${q} sh → ${p}`;
    }
    if (side === "ASK") return `dời ${q} cp xuống ${p}`;
    if (side === "BID") return `dời ${q} cp lên ${p}`;
    return `dời ${q} cp → ${p}`;
  }

  if (kind === "SWEEP") {
    const levels = Array.isArray(det.levels) ? det.levels.length : null;
    const n = levels != null && levels > 0 ? levels : Number(det.s_pre) > 0 ? Math.max(1, Math.round(Number(det.s_pre))) : 1;
    if (lang === "en") return `swept ${n} level${n === 1 ? "" : "s"}`;
    return `quét ${n} mức`;
  }

  if (kind === "STALE" || kind === "STALE_BOOK") {
    return lang === "en" ? "stale book state" : "sổ lệch thời gian";
  }

  if (kind === "MULTI_LEVEL_PULL") {
    const n = Array.isArray(det.levels) ? det.levels.length : 0;
    const q = formatQty(Number(det.total_qty ?? det.net_cancel ?? row.qty ?? 0), lang);
    if (lang === "en") return `multi-pull ${n} lv · ${q} sh`;
    return `kéo đa mức ${n} · ${q} cp`;
  }

  const q = formatQty(Number(row.qty ?? det.net_cancel ?? 0), lang);
  return q !== "—" ? q : "—";
}
