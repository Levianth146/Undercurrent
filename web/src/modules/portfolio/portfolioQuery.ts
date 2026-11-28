import { apiGet } from "../../api/client";

export type Holding = {
  symbol?: string;
  qty?: number;
  qty_settled?: number;
  unsettled_qty?: number;
  avg_px?: string | null;
  last_px?: string | null;
  mtm_vnd?: string | null;
  weight?: number | null;
};

export type SettleLot = {
  symbol?: string;
  side?: string;
  qty?: number;
  settle_on?: string;
  trade_date?: string;
};

export type PortfolioSnapshot = {
  cash_vnd?: string;
  cash?: string;
  nav_vnd?: string;
  equity_vnd?: string;
  weight_warn?: number;
  weight_reject?: number;
  holdings?: Holding[];
  positions?: Holding[];
  settled?: Record<string, number>;
  unsettled?: Record<string, number>;
  settlement_calendar?: SettleLot[];
  same_day_trades?: Record<string, unknown>[];
  last_fill_ts?: string | null;
  snapshot_label?: { vi?: string; en?: string };
  reserves?: { buy_cash_vnd?: string; sell_qty?: Record<string, number> };
};

/** One cache entry per (portfolio, date, slot), shared by the list and the detail view. */
export function portfolioQuery(code: string, date: string, slot: string, refreshKey: number) {
  return {
    queryKey: ["portfolio", code, date, slot, refreshKey],
    queryFn: () =>
      apiGet<PortfolioSnapshot>(
        `/portfolio/${encodeURIComponent(code)}?date=${date}&at=${encodeURIComponent(slot)}`,
      ),
  };
}
