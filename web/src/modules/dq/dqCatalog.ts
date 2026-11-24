/** Human sentences for DQ issue codes — code stays in tooltip. */
import type { Lang } from "../../state/prefs";

const TECH = new Set(["PIPELINE_STATS", "UNSUPPORTED_TOPIC"]);

const VI: Record<string, (n: number) => string> = {
  DUPLICATE_SUPPRESSED: (n) => `Khung trùng lặp đã loại — ${n} mã (bình thường)`,
  STALE_REGRESS: (n) => `Khung đến sai thứ tự đã bỏ — ${n} mã`,
  FOREIGN_SEED_LATE: (n) => `Dữ liệu khối ngoại bắt đầu muộn (~09:16) — ${n} mã`,
  FEED_GAP: (n) => `Khoảng trống feed — ${n}`,
  WS_DISCONNECT: (n) => `Ngắt WebSocket trong phiên — ${n}`,
  MALFORMED: (n) => `Khung lỗi định dạng — ${n}`,
  MALFORMED_FIELD: (n) => `Trường malformed — ${n}`,
  PHASE_MISMATCH: (n) => `Lệch pha phiên — ${n}`,
  AUCTION_CARRYOVER: (n) => `Carry-over từ phiên đấu giá — ${n}`,
  PIPELINE_STATS: (n) => `Thống kê pipeline — ${n}`,
  UNSUPPORTED_TOPIC: (n) => `Topic không hỗ trợ — ${n}`,
  STALE_BOOK: (n) => `Sổ lệnh cũ (STALE_BOOK) — ${n}`,
  NO_TRADE: (n) => `Không có khớp lệnh trong bar — ${n}`,
  PARTIAL: (n) => `Bar thiếu dữ liệu (PARTIAL) — ${n}`,
  NO_DATA: (n) => `Thiếu dữ liệu — ${n}`,
  CLOCK_SKEW: (n) => `Lệch đồng hồ — ${n}`,
  BAD_TICK: (n) => `Tick giá không hợp lệ — ${n}`,
  CROSS_BOOK: (n) => `Sổ lệnh chéo giá — ${n}`,
  SIM_LEDGER: (n) => `Ledger mô phỏng — ${n}`,
};

const EN: Record<string, (n: number) => string> = {
  DUPLICATE_SUPPRESSED: (n) => `Duplicate frames suppressed — ${n} symbols (normal)`,
  STALE_REGRESS: (n) => `Out-of-order frames dropped — ${n} symbols`,
  FOREIGN_SEED_LATE: (n) => `Foreign flow seed started late (~09:16) — ${n} symbols`,
  FEED_GAP: (n) => `Feed gaps — ${n}`,
  WS_DISCONNECT: (n) => `WebSocket disconnects — ${n}`,
  MALFORMED: (n) => `Malformed frames — ${n}`,
  MALFORMED_FIELD: (n) => `Malformed fields — ${n}`,
  PHASE_MISMATCH: (n) => `Session phase mismatch — ${n}`,
  AUCTION_CARRYOVER: (n) => `Auction carry-over — ${n}`,
  PIPELINE_STATS: (n) => `Pipeline stats — ${n}`,
  UNSUPPORTED_TOPIC: (n) => `Unsupported topic — ${n}`,
  STALE_BOOK: (n) => `Stale book — ${n}`,
  NO_TRADE: (n) => `No-trade bars — ${n}`,
  PARTIAL: (n) => `Partial bars — ${n}`,
  NO_DATA: (n) => `Missing data — ${n}`,
  CLOCK_SKEW: (n) => `Clock skew — ${n}`,
  BAD_TICK: (n) => `Bad ticks — ${n}`,
  CROSS_BOOK: (n) => `Crossed book — ${n}`,
  SIM_LEDGER: (n) => `Sim ledger — ${n}`,
};

export function isTechnicalIssue(code: string | null | undefined): boolean {
  return TECH.has(String(code || "").toUpperCase());
}

export function dqIssueSentence(
  lang: Lang,
  code: string | null | undefined,
  count: number,
): string {
  const u = String(code || "").toUpperCase();
  const table = lang === "en" ? EN : VI;
  const fn = table[u];
  if (fn) return fn(count);
  return lang === "en"
    ? `${u.replaceAll("_", " ")} — ${count}`
    : `${u.replaceAll("_", " ")} — ${count}`;
}
