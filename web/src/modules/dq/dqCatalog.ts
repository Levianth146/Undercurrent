/** Human sentences for DQ issue codes — the code itself stays in the row tooltip. */
import type { Lang } from "../../state/prefs";

const TECH = new Set(["PIPELINE_STATS", "UNSUPPORTED_TOPIC"]);

type Sentence = (n: number) => string;

const VI: Record<string, Sentence> = {
  DUPLICATE: (n) => `Khung trùng lặp — ${n}`,
  DUPLICATE_SUPPRESSED: (n) => `Khung trùng lặp đã loại — ${n} mã (bình thường)`,
  STALE_REGRESS: (n) => `Khung đến sai thứ tự đã bỏ — ${n} mã`,
  OUT_OF_ORDER: (n) => `Khung đến sai thứ tự — ${n}`,
  LATE: (n) => `Khung đến trễ — ${n}`,
  STALE: (n) => `Mã không được cập nhật — ${n}`,
  STALE_BOOK: (n) => `Sổ lệnh cũ — ${n}`,
  GAP: (n) => `Nhảy số thứ tự khung — ${n}`,
  FEED_GAP: (n) => `Khoảng trống luồng dữ liệu — ${n}`,
  WS_DISCONNECT: (n) => `Ngắt kết nối WebSocket trong phiên — ${n}`,
  AUTH_EXPIRED: (n) => `Phiên đăng nhập hết hạn — ${n}`,
  RATE_LIMITED: (n) => `Bị giới hạn tần suất gọi — ${n}`,
  MALFORMED: (n) => `Khung lỗi định dạng — ${n}`,
  MALFORMED_FIELD: (n) => `Trường dữ liệu lỗi định dạng — ${n}`,
  UNIT_SUSPECT: (n) => `Nghi sai đơn vị — ${n}`,
  CUM_RESET: (n) => `Số lũy kế bị đặt lại — ${n}`,
  CROSSED_OR_LOCKED_BOOK: (n) => `Sổ lệnh chéo hoặc khóa giá — ${n}`,
  CROSS_BOOK: (n) => `Sổ lệnh chéo giá — ${n}`,
  OFF_TICK: (n) => `Giá lệch bước giá — ${n}`,
  BAD_TICK: (n) => `Giá không hợp lệ — ${n}`,
  BAND_MISMATCH: (n) => `Lệch biên độ trần sàn — ${n}`,
  RECON_MISMATCH: (n) => `Đối soát hai nguồn không khớp — ${n}`,
  FOREIGN_SEED_LATE: (n) => `Dữ liệu khối ngoại bắt đầu muộn (~09:16) — ${n} mã`,
  PHASE_MISMATCH: (n) => `Lệch pha phiên — ${n}`,
  AUCTION_CARRYOVER: (n) => `Dữ liệu chuyển tiếp từ phiên đấu giá — ${n}`,
  PIPELINE_STATS: (n) => `Thống kê xử lý dữ liệu — ${n}`,
  UNSUPPORTED_TOPIC: (n) => `Kênh dữ liệu chưa hỗ trợ — ${n}`,
  NO_TRADE: (n) => `Phút không có khớp lệnh — ${n}`,
  PARTIAL: (n) => `Phút thiếu dữ liệu — ${n}`,
  NO_DATA: (n) => `Thiếu dữ liệu — ${n}`,
  CLOCK_SKEW: (n) => `Lệch đồng hồ — ${n}`,
  SIM_LEDGER: (n) => `Sổ cái mô phỏng — ${n}`,
  HOLDING_WEIGHT_BREACH: (n) => `Mã nắm giữ vượt trần tỷ trọng — ${n}`,
  ORPHAN_BUY_RESERVE: (n) => `Tiền tạm giữ mua không còn lệnh chờ — ${n}`,
  OVERNIGHT_DAY_ORDER: (n) => `Lệnh trong ngày còn chờ qua đêm (mô phỏng) — ${n}`,
  SIM_RESULT_DRIFT: (n) => `Kết quả mô phỏng lệch so với bản đã lưu — ${n}`,
  CORPORATE_ACTION_REBASE: (n) => `Giá lịch sử được điều chỉnh lại sau sự kiện doanh nghiệp — ${n} mã`,
};

const EN: Record<string, Sentence> = {
  DUPLICATE: (n) => `Duplicate frames — ${n}`,
  DUPLICATE_SUPPRESSED: (n) => `Duplicate frames suppressed — ${n} symbols (normal)`,
  STALE_REGRESS: (n) => `Out-of-order frames dropped — ${n} symbols`,
  OUT_OF_ORDER: (n) => `Out-of-order frames — ${n}`,
  LATE: (n) => `Late frames — ${n}`,
  STALE: (n) => `Symbols without updates — ${n}`,
  STALE_BOOK: (n) => `Stale book — ${n}`,
  GAP: (n) => `Sequence jumps — ${n}`,
  FEED_GAP: (n) => `Feed gaps — ${n}`,
  WS_DISCONNECT: (n) => `WebSocket disconnects — ${n}`,
  AUTH_EXPIRED: (n) => `Login session expired — ${n}`,
  RATE_LIMITED: (n) => `Rate limit hits — ${n}`,
  MALFORMED: (n) => `Malformed frames — ${n}`,
  MALFORMED_FIELD: (n) => `Malformed fields — ${n}`,
  UNIT_SUSPECT: (n) => `Suspect units — ${n}`,
  CUM_RESET: (n) => `Cumulative counter resets — ${n}`,
  CROSSED_OR_LOCKED_BOOK: (n) => `Crossed or locked book — ${n}`,
  CROSS_BOOK: (n) => `Crossed book — ${n}`,
  OFF_TICK: (n) => `Off-tick prices — ${n}`,
  BAD_TICK: (n) => `Bad ticks — ${n}`,
  BAND_MISMATCH: (n) => `Price band mismatch — ${n}`,
  RECON_MISMATCH: (n) => `Source reconciliation mismatch — ${n}`,
  FOREIGN_SEED_LATE: (n) => `Foreign flow seed started late (~09:16) — ${n} symbols`,
  PHASE_MISMATCH: (n) => `Session phase mismatch — ${n}`,
  AUCTION_CARRYOVER: (n) => `Auction carry-over — ${n}`,
  PIPELINE_STATS: (n) => `Pipeline stats — ${n}`,
  UNSUPPORTED_TOPIC: (n) => `Unsupported topic — ${n}`,
  NO_TRADE: (n) => `No-trade bars — ${n}`,
  PARTIAL: (n) => `Partial bars — ${n}`,
  NO_DATA: (n) => `Missing data — ${n}`,
  CLOCK_SKEW: (n) => `Clock skew — ${n}`,
  SIM_LEDGER: (n) => `Sim ledger — ${n}`,
  HOLDING_WEIGHT_BREACH: (n) => `Holdings above the weight cap — ${n}`,
  ORPHAN_BUY_RESERVE: (n) => `Buy reserve without a working order — ${n}`,
  OVERNIGHT_DAY_ORDER: (n) => `Day order left working overnight (simulated) — ${n}`,
  SIM_RESULT_DRIFT: (n) => `Sim result differs from the stored one — ${n}`,
  CORPORATE_ACTION_REBASE: (n) => `Price history re-adjusted after a corporate action — ${n} symbols`,
};

export const DQ_CODES: string[] = Object.keys(VI);

export function isTechnicalIssue(code: string | null | undefined): boolean {
  return TECH.has(String(code || "").toUpperCase());
}

export function dqIssueSentence(
  lang: Lang,
  code: string | null | undefined,
  count: number,
): string {
  const fn = (lang === "en" ? EN : VI)[String(code || "").toUpperCase()];
  if (fn) return fn(count);
  return lang === "en" ? `Unclassified issue — ${count}` : `Sự cố chưa phân loại — ${count}`;
}
