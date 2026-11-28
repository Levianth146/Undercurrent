import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AgGridReact } from "ag-grid-react";
import type { ColDef, ICellRendererParams } from "ag-grid-community";
import { apiGet } from "../../api/client";
import { PanelTitleStrip } from "../../components/PanelTitleStrip";
import { PanelState } from "../../components/PanelState";
import { ChartFrame } from "../../components/ChartFrame";
import { WeightBar } from "../../components/WeightBar";
import { axisMax } from "../../charts/axisRange";
import { t } from "../../i18n";
import { gridLocaleText } from "../../i18n/labels";
import type { Lang } from "../../state/prefs";
import { formatVnd, formatVndFull } from "../../format/vnd";
import { formatQty } from "../../format/qty";
import { formatPrice } from "../../format/price";
import { formatPct } from "../../format/pct";
import { buildGridTheme, gridDefaultColDef } from "../../theme/agGridTheme";
import { fitAgGridToViewport } from "../../utils/fitAgGrid";
import {
  categoryAxisLabel,
  chartGrid,
  chartLegend,
  useChartColors,
  monoTooltip,
  valueAxis,
} from "../../charts/ucChart";
import { whenLoaded } from "../../format/pending";

type Holding = {
  symbol?: string;
  qty?: number;
  qty_settled?: number;
  unsettled_qty?: number;
  avg_px?: string | null;
  last_px?: string | null;
  mtm_vnd?: string | null;
  weight?: number | null;
};

type SettleLot = {
  symbol?: string;
  side?: string;
  qty?: number;
  settle_on?: string;
  trade_date?: string;
};

export function PortfolioPanel({
  lang,
  date,
  slot,
  refreshKey,
}: {
  lang: Lang;
  date: string;
  slot: string;
  refreshKey: number;
}) {
  const theme = useMemo(() => buildGridTheme("quartz"), []);
  const [narrow, setNarrow] = useState(
    () => (typeof window !== "undefined" ? window.innerWidth < 1400 : false),
  );
  useEffect(() => {
    const onResize = () => setNarrow(window.innerWidth < 1400);
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);
  const q = useQuery({
    queryKey: ["portfolio", date, slot, refreshKey],
    queryFn: () =>
      apiGet<{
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
        snapshot_label?: { vi?: string; en?: string };
        reserves?: { buy_cash_vnd?: string; sell_qty?: Record<string, number> };
      }>(`/portfolio/sim_default?date=${date}&at=${encodeURIComponent(slot)}`),
  });
  const d = q.data?.body.data;
  const snapLabel =
    lang === "en"
      ? d?.snapshot_label?.en || `At slot ${slot}`
      : d?.snapshot_label?.vi || `Tại slot ${slot}`;
  const dayTrades = (d?.same_day_trades || []) as Record<string, unknown>[];
  const holdings = (d?.holdings || d?.positions || []) as Holding[];
  const warn = d?.weight_warn ?? 0.2;
  const reject = d?.weight_reject ?? 0.3;
  const cal = d?.settlement_calendar || [];
  const analysis = useQuery({
    queryKey: ["portfolio-analysis", date, slot, refreshKey],
    queryFn: () =>
      apiGet<{
        nav_history?: { session_date?: string; nav_vnd?: string; cash_vnd?: string }[];
        weight_history?: Record<string, unknown>[];
        latest_pnl?: { symbol?: string; pnl_vnd?: string; mtm_vnd?: string }[];
        cash_ledger?: Record<string, unknown>[];
      }>(`/portfolio/sim_default/analysis?date=${date}&at=${encodeURIComponent(slot)}`),
  });
  const colors = useChartColors();
  const a = analysis.data?.body.data;
  const navOpt = useMemo(() => {
    const pts = a?.nav_history || [];
    return {
      backgroundColor: "transparent",
      animation: false,
      grid: chartGrid(),
      tooltip: monoTooltip(colors),
      xAxis: {
        type: "category" as const,
        data: pts.map((p) => p.session_date || ""),
        axisLabel: categoryAxisLabel(colors),
      },
      yAxis: valueAxis(colors, lang, "vnd", {
        scale: true,
        splitLine: { lineStyle: { color: colors.grid } },
      }),
      series: [
        {
          type: "line" as const,
          showSymbol: false,
          data: pts.map((p) => Number(p.nav_vnd || 0)),
          lineStyle: { width: 1.5, color: colors.accent },
        },
      ],
    };
  }, [a?.nav_history, colors, lang]);
  const weightOpt = useMemo(() => {
    const pts = a?.weight_history || [];
    const syms = new Set<string>();
    for (const p of pts) {
      for (const k of Object.keys(p)) {
        if (k !== "session_date") syms.add(k);
      }
    }
    const xs = pts.map((p) => String(p.session_date || ""));
    const symList = [...syms].slice(0, 6);
    return {
      backgroundColor: "transparent",
      animation: false,
      grid: chartGrid(),
      tooltip: monoTooltip(colors),
      legend: chartLegend(colors, symList),
      xAxis: { type: "category" as const, data: xs, axisLabel: categoryAxisLabel(colors) },
      yAxis: {
        type: "value" as const,
        splitNumber: 5,
        axisLabel: {
          ...categoryAxisLabel(colors),
          formatter: (v: number) => `${(v * 100).toFixed(0)}%`,
        },
        splitLine: { lineStyle: { color: colors.grid } },
        min: 0,
        max: axisMax(
          pts.flatMap((pt) => symList.map((sym) => (pt[sym] == null ? null : Number(pt[sym])))),
          [warn, reject],
        ),
      },
      series: symList.map((sym, idx) => ({
        name: sym,
        type: "line" as const,
        showSymbol: false,
        data: pts.map((p) => {
          const v = p[sym];
          return typeof v === "number" ? v : v != null ? Number(v) : null;
        }),
        ...(idx === 0
          ? {
              markLine: {
                symbol: "none",
                silent: true,
                label: { show: false },
                lineStyle: { type: "dashed" as const, width: 1 },
                data: [
                  { yAxis: warn, lineStyle: { color: colors.warn } },
                  { yAxis: reject, lineStyle: { color: colors.down } },
                ],
              },
            }
          : {}),
      })),
    };
  }, [a?.weight_history, colors, lang, warn, reject]);
  const pnlCols = useMemo<ColDef<{ symbol?: string; pnl_vnd?: string; mtm_vnd?: string }>[]>(
    () => [
      { field: "symbol", headerName: t(lang, "col.symbol"), width: 80 },
      {
        field: "pnl_vnd",
        headerName: t(lang, "portfolio.pnl"),
        flex: 1,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) => formatVndFull(p.value as string | null | undefined, lang),
      },
    ],
    [lang],
  );
  const ledgerCols = useMemo<ColDef<Record<string, unknown>>[]>(
    () => [
      {
        field: "kind",
        headerName: t(lang, "col.type"),
        width: 100,
        minWidth: 92,
        headerTooltip: t(lang, "col.type"),
        tooltipValueGetter: (p) => {
          const k = String(p.value || "");
          if (k === "T+2_pending") {
            const full = t(lang, "portfolio.ledger.t2.full");
            return full !== "portfolio.ledger.t2.full" ? full : t(lang, "portfolio.ledger.t2");
          }
          return undefined;
        },
        valueFormatter: (p) => {
          const k = String(p.value || "");
          if (k === "buy" || k === "BUY") return t(lang, "portfolio.ledger.buy");
          if (k === "sell" || k === "SELL") return t(lang, "portfolio.ledger.sell");
          if (k === "fee") return t(lang, "portfolio.ledger.fee");
          if (k === "opening_cash") return t(lang, "portfolio.ledger.opening");
          if (k === "T+2_pending") return t(lang, "portfolio.ledger.t2");
          return k || "—";
        },
      },
      { field: "session_date", headerName: t(lang, "col.date"), width: 100, minWidth: 92, cellClass: "uc-num" },
      { field: "symbol", headerName: t(lang, "col.symbol"), width: 72, minWidth: 64 },
      {
        field: "side",
        headerName: t(lang, "col.side"),
        width: 64,
        minWidth: 56,
        valueFormatter: (p) => {
          const s = String(p.value || "").toUpperCase();
          if (s === "BUY") return t(lang, "order.side.BUY");
          if (s === "SELL") return t(lang, "order.side.SELL");
          return s || "—";
        },
      },
      {
        field: "cash_vnd",
        headerName: t(lang, "portfolio.cash"),
        minWidth: 108,
        width: 116,
        type: "rightAligned",
        cellClass: "uc-num",
        valueGetter: (p) => {
          const k = String(p.data?.kind || "");
          if (k === "T+2_pending") return null;
          return p.data?.cash_vnd;
        },
        valueFormatter: (p) => formatVndFull(p.value as string | null | undefined, lang),
      },
      {
        field: "settle_on",
        headerName: t(lang, "portfolio.settleDate"),
        headerTooltip: (() => {
          const full = t(lang, "portfolio.settleDate.full");
          return full !== "portfolio.settleDate.full" ? full : t(lang, "portfolio.settleDate");
        })(),
        width: 100,
        minWidth: 92,
        cellClass: "uc-num",
      },
    ],
    [lang],
  );

  const cols = useMemo<ColDef<Holding>[]>(
    () => {
      const tip = (shortKey: string, fullKey: string) => {
        const full = t(lang, fullKey);
        return full !== fullKey ? full : t(lang, shortKey);
      };
      const out: ColDef<Holding>[] = [
      { field: "symbol", headerName: t(lang, "col.symbol"), width: 72, minWidth: 64, pinned: "left", flex: 0 },
      {
        field: "qty",
        headerName: t(lang, "col.qty"),
        width: 100,
        minWidth: 92,
        flex: 1,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) => formatQty(p.value as number | null | undefined, lang),
      },
      {
        field: "last_px",
        headerName: t(lang, "portfolio.lastPx"),
        headerTooltip: tip("portfolio.lastPx", "portfolio.lastPx.full"),
        width: 96,
        minWidth: 88,
        flex: 1,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) => formatPrice(p.value as string | null | undefined, lang),
      },
      {
        field: "mtm_vnd",
        headerName: t(lang, "portfolio.mtm.full"),
        headerTooltip: tip("portfolio.mtm", "portfolio.mtm.full"),
        width: 110,
        minWidth: 100,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) => formatVndFull(p.value as string | null | undefined, lang),
      },
      {
        field: "weight",
        headerName: t(lang, "portfolio.weight"),
        width: 120,
        minWidth: 100,
        type: "rightAligned",
        cellClass: "uc-num",
        cellRenderer: (p: ICellRendererParams<Holding>) => {
          const w = p.value as number | null;
          const text =
            w == null || Number.isNaN(Number(w))
              ? "—"
              : formatPct(Number(w) * 100, lang, { asFraction: false, digits: 1 });
          return <WeightBar weight={w} warn={warn} reject={reject} text={text} />;
        },
      },
      {
        field: "qty_settled",
        headerName: t(lang, "portfolio.settled"),
        headerTooltip: tip("portfolio.settled", "portfolio.settled.full"),
        width: 88,
        minWidth: 80,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) => formatQty(p.value as number | null | undefined, lang),
      },
      {
        field: "unsettled_qty",
        headerName: t(lang, "portfolio.unsettled"),
        headerTooltip: tip("portfolio.unsettled", "portfolio.unsettled.full"),
        width: 120,
        minWidth: 100,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) => formatQty(p.value as number | null | undefined, lang),
      },
    ];
      if (narrow) {
        // Below 1400: hide price + unsettled; keep symbol/qty/MTM/settled (+ weight if space)
        return out.filter(
          (c) => c.field !== "last_px" && c.field !== "unsettled_qty" && c.field !== "weight",
        );
      }
      return out;
    },
    [lang, warn, reject, narrow],
  );

  const calCols = useMemo<ColDef<SettleLot>[]>(
    () => [
      {
        field: "settle_on",
        headerName: t(lang, "portfolio.settleDate"),
        headerTooltip: (() => {
          const full = t(lang, "portfolio.settleDate.full");
          return full !== "portfolio.settleDate.full" ? full : t(lang, "portfolio.settleDate");
        })(),
        width: 100,
        minWidth: 92,
        cellClass: "uc-num",
      },
      { field: "symbol", headerName: t(lang, "col.symbol"), width: 72, minWidth: 64 },
      {
        field: "side",
        headerName: t(lang, "col.side"),
        width: 64,
        minWidth: 56,
        valueFormatter: (p) => {
          const s = String(p.value || "").toUpperCase();
          if (s === "BUY") return t(lang, "order.side.BUY");
          if (s === "SELL") return t(lang, "order.side.SELL");
          return s || "—";
        },
      },
      {
        field: "qty",
        headerName: t(lang, "col.qty"),
        width: 90,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) => formatQty(p.value as number | null | undefined, lang),
      },
      { field: "trade_date", headerName: t(lang, "portfolio.tradeDate"), width: 110, cellClass: "uc-num" },
    ],
    [lang],
  );

  const cash = d?.cash_vnd ?? d?.cash;
  const weightBars = holdings
    .filter((h) => h.symbol && h.weight != null)
    .slice(0, 8)
    .map((h) => ({
      symbol: String(h.symbol),
      weight: Number(h.weight),
      text: formatPct(Number(h.weight) * 100, lang, { asFraction: false, digits: 1 }),
    }));
  const holdingsH = Math.max(160, Math.min(24 + 22 * Math.max(holdings.length, 6) + 4, 280));

  return (
    <div className="uc-panel-stack" data-testid="portfolio-panel">
      <PanelTitleStrip
        lang={lang}
        title={t(lang, "nav.portfolio")}
        descKey="panel.desc.portfolio"
        quality={q.data?.body.quality}
        runId={q.data?.body.run_id}
        configHash={q.data?.body.engine_config_hash}
        pending={q.isLoading}
      />
      {q.isLoading ? <PanelState lang={lang} kind="loading" /> : null}
      <div
        style={{
          padding: "0 10px",
          fontFamily: "var(--font-num)",
          fontSize: 12,
          display: "flex",
          gap: 16,
          flexWrap: "wrap",
        }}
      >
        <span data-testid="portfolio-snapshot-label" style={{ fontFamily: "var(--font-ui)" }}>
          {snapLabel}
        </span>
        <span>
          {t(lang, "portfolio.cash")}: {whenLoaded(lang, q.isLoading, formatVnd(cash, lang))}
        </span>
        <span>
          {t(lang, "portfolio.nav")}: {whenLoaded(lang, q.isLoading, formatVnd(d?.nav_vnd, lang))}
        </span>
        <span style={{ color: "var(--muted)", fontFamily: "var(--font-ui)" }}>
          {t(lang, "portfolio.weightLimits")}
        </span>
        {dayTrades.length > 0 ? (
          <span data-testid="portfolio-same-day-trades" title={t(lang, "portfolio.dayTrades.tip")}>
            {t(lang, "portfolio.dayTrades.label")}: {dayTrades.length}
          </span>
        ) : null}
      </div>
      {/* Top: holdings | weight bars with limits */}
      <div
        className="uc-chart-row"
        style={{ flex: "0 0 auto", minHeight: holdingsH, height: "auto" }}
        data-testid="portfolio-top-row"
      >
        <div
          className="ag-theme-uc"
          style={{ flex: "3 1 60%", minWidth: "60%", height: holdingsH }}
          data-testid="portfolio-holdings"
          data-uc-grid-min
        >
          <AgGridReact<Holding>
            theme={theme}
            rowData={holdings}
            loading={q.isLoading}
            columnDefs={cols}
            defaultColDef={gridDefaultColDef}
            localeText={gridLocaleText(lang)}
            suppressHorizontalScroll
            onGridSizeChanged={(e) => fitAgGridToViewport(e.api)}
            onFirstDataRendered={(e) => fitAgGridToViewport(e.api)}
          />
        </div>
        <div
          style={{
            flex: "1 1 30%",
            minWidth: 140,
            maxWidth: "40%",
            border: "1px solid var(--grid)",
            background: "var(--panel)",
            padding: "8px 10px",
            overflow: "auto",
          }}
          data-testid="portfolio-weight-bars"
        >
          <strong style={{ fontFamily: "var(--font-ui)", fontSize: 12 }}>
            {t(lang, "portfolio.weight")} · {t(lang, "portfolio.weightLimits")}
          </strong>
          <div style={{ marginTop: 8, display: "flex", flexDirection: "column", gap: 6 }}>
            {weightBars.length === 0 ? (
              <span style={{ color: "var(--muted)" }}>
                {whenLoaded(lang, q.isLoading, t(lang, "state.noData"))}
              </span>
            ) : (
              weightBars.map((w) => (
                <div key={w.symbol} style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <span style={{ width: 48, fontFamily: "var(--font-ui)" }}>{w.symbol}</span>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <WeightBar weight={w.weight} warn={warn} reject={reject} text={w.text} />
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
      {/* NAV | weight history */}
      <div className="uc-chart-row" style={{ flex: "1 1 260px", minHeight: 260 }}>
        <div className="uc-chart-host">
          <ChartFrame
            lang={lang}
            title={t(lang, "portfolio.navHistory")}
            option={navOpt}
            loading={analysis.isLoading}
            fill
            exportName="portfolio-nav"
          />
        </div>
        <div className="uc-chart-host">
          <ChartFrame
            lang={lang}
            title={t(lang, "portfolio.weightHistory")}
            option={weightOpt}
            loading={analysis.isLoading}
            fill
            exportName="portfolio-weights"
          />
        </div>
      </div>
      {/* P&L | cash ledger */}
      <div
        className="uc-chart-row"
        style={{ flex: "0 0 auto", minHeight: 160, height: "auto" }}
        data-testid="portfolio-pnl-ledger"
      >
        <div style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", minHeight: 160 }}>
          <strong style={{ padding: "0 10px", fontFamily: "var(--font-ui)" }}>
            {t(lang, "portfolio.dailyPnl")}
          </strong>
          <div className="ag-theme-uc" style={{ flex: 1, minHeight: 160 }} data-uc-grid-min>
            <AgGridReact
              theme={theme}
              rowData={a?.latest_pnl || []}
              loading={analysis.isLoading}
              columnDefs={pnlCols}
              defaultColDef={gridDefaultColDef}
              localeText={gridLocaleText(lang)}
            />
          </div>
        </div>
        <div style={{ flex: 1.2, minWidth: 0, display: "flex", flexDirection: "column", minHeight: 160 }}>
          <strong style={{ padding: "0 10px", fontFamily: "var(--font-ui)" }}>
            {t(lang, "portfolio.cashLedger")}
          </strong>
          <div className="ag-theme-uc" style={{ flex: 1, minHeight: 160 }} data-uc-grid-min>
            <AgGridReact
              theme={theme}
              rowData={(a?.cash_ledger || []).slice(-40)}
              loading={analysis.isLoading}
              columnDefs={ledgerCols}
              defaultColDef={gridDefaultColDef}
              localeText={gridLocaleText(lang)}
            />
          </div>
        </div>
      </div>
      {cal.length ? (
        <>
          <strong style={{ padding: "0 10px", fontFamily: "var(--font-ui)" }}>
            {t(lang, "portfolio.settlementCal")}
          </strong>
          <div
            className="ag-theme-uc"
            style={{ height: Math.max(160, Math.min(24 + 22 * cal.length + 4, 200)) }}
            data-uc-grid-min
          >
            <AgGridReact<SettleLot>
              theme={theme}
              rowData={cal}
              columnDefs={calCols}
              defaultColDef={gridDefaultColDef}
              localeText={gridLocaleText(lang)}
            />
          </div>
        </>
      ) : (
        <div className="uc-empty-one-line">
          {t(lang, "portfolio.settlementCal")}:{" "}
          {whenLoaded(lang, q.isLoading, t(lang, "state.noData"))}
        </div>
      )}
    </div>
  );
}
