import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { AgGridReact } from "ag-grid-react";
import type { ColDef, ICellRendererParams } from "ag-grid-community";
import { apiGet } from "../../api/client";
import { PanelTitleStrip } from "../../components/PanelTitleStrip";
import { PanelState } from "../../components/PanelState";
import { ChartFrame } from "../../components/ChartFrame";
import { WeightBar } from "../../components/WeightBar";
import { t } from "../../i18n";
import { gridLocaleText } from "../../i18n/labels";
import type { Lang } from "../../state/prefs";
import { formatVnd } from "../../format/vnd";
import { formatQty } from "../../format/qty";
import { formatPrice } from "../../format/price";
import { formatPct } from "../../format/pct";
import { buildGridTheme, gridDefaultColDef } from "../../theme/agGridTheme";
import { cssChartColors, monoTooltip } from "../../charts/ucChart";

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
  refreshKey,
}: {
  lang: Lang;
  date: string;
  refreshKey: number;
}) {
  const theme = useMemo(() => buildGridTheme("quartz"), []);
  const q = useQuery({
    queryKey: ["portfolio", date, refreshKey],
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
        reserves?: { buy_cash_vnd?: string; sell_qty?: Record<string, number> };
      }>(`/portfolio/sim_default?date=${date}`),
  });
  const d = q.data?.body.data;
  const holdings = (d?.holdings || d?.positions || []) as Holding[];
  const warn = d?.weight_warn ?? 0.2;
  const reject = d?.weight_reject ?? 0.3;
  const cal = d?.settlement_calendar || [];
  const analysis = useQuery({
    queryKey: ["portfolio-analysis", date, refreshKey],
    queryFn: () =>
      apiGet<{
        nav_history?: { session_date?: string; nav_vnd?: string; cash_vnd?: string }[];
        weight_history?: Record<string, unknown>[];
        latest_pnl?: { symbol?: string; pnl_vnd?: string; mtm_vnd?: string }[];
        cash_ledger?: Record<string, unknown>[];
      }>(`/portfolio/sim_default/analysis?date=${date}`),
  });
  const colors = useMemo(() => cssChartColors(), []);
  const a = analysis.data?.body.data;
  const navOpt = useMemo(() => {
    const pts = a?.nav_history || [];
    const loc = lang === "en" ? "en-US" : "vi-VN";
    const fmtNav = (v: number) => {
      const abs = Math.abs(v);
      if (abs >= 1e9) {
        const n = (v / 1e9).toLocaleString(loc, { maximumFractionDigits: 1 });
        return lang === "en" ? `${n}bn` : `${n} tỷ`;
      }
      if (abs >= 1e6) {
        const n = (v / 1e6).toLocaleString(loc, { maximumFractionDigits: 0 });
        return lang === "en" ? `${n}m` : `${n} tr`;
      }
      return v.toLocaleString(loc, { maximumFractionDigits: 0 });
    };
    return {
      backgroundColor: "transparent",
      animation: false,
      grid: { left: 56, right: 12, top: 16, bottom: 32 },
      tooltip: monoTooltip(colors),
      xAxis: {
        type: "category" as const,
        data: pts.map((p) => p.session_date || ""),
        axisLabel: { color: colors.muted, fontSize: 10 },
      },
      yAxis: {
        type: "value" as const,
        scale: true,
        axisLabel: {
          color: colors.muted,
          fontSize: 10,
          formatter: (v: number) => fmtNav(v),
        },
        splitLine: { lineStyle: { color: colors.grid } },
      },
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
    return {
      backgroundColor: "transparent",
      animation: false,
      grid: { left: 44, right: 12, top: 28, bottom: 32 },
      tooltip: monoTooltip(colors),
      legend: { textStyle: { color: colors.text, fontSize: 10 } },
      xAxis: { type: "category" as const, data: xs, axisLabel: { color: colors.muted, fontSize: 10 } },
      yAxis: {
        type: "value" as const,
        axisLabel: {
          color: colors.muted,
          fontSize: 10,
          formatter: (v: number) => `${(v * 100).toFixed(0)}%`,
        },
        splitLine: { lineStyle: { color: colors.grid } },
        max: 0.4,
      },
      series: [...syms].slice(0, 6).map((sym) => ({
        name: sym,
        type: "line" as const,
        showSymbol: false,
        data: pts.map((p) => {
          const v = p[sym];
          return typeof v === "number" ? v : v != null ? Number(v) : null;
        }),
      })),
    };
  }, [a?.weight_history, colors]);
  const pnlCols = useMemo<ColDef<{ symbol?: string; pnl_vnd?: string; mtm_vnd?: string }>[]>(
    () => [
      { field: "symbol", headerName: t(lang, "col.symbol"), width: 80 },
      {
        field: "pnl_vnd",
        headerName: t(lang, "portfolio.pnl"),
        flex: 1,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) => formatVnd(p.value as string | null | undefined, lang),
      },
    ],
    [lang],
  );
  const ledgerCols = useMemo<ColDef<Record<string, unknown>>[]>(
    () => [
      {
        field: "kind",
        headerName: t(lang, "col.type"),
        width: 130,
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
      { field: "session_date", headerName: t(lang, "col.date"), width: 110, cellClass: "uc-num" },
      { field: "symbol", headerName: t(lang, "col.symbol"), width: 80 },
      { field: "side", headerName: t(lang, "col.side"), width: 70 },
      {
        field: "cash_vnd",
        headerName: t(lang, "portfolio.cash"),
        width: 130,
        type: "rightAligned",
        cellClass: "uc-num",
        valueGetter: (p) => p.data?.cash_vnd ?? p.data?.cash_proceeds,
        valueFormatter: (p) => formatVnd(p.value as string | null | undefined, lang),
      },
      { field: "settle_on", headerName: t(lang, "col.date"), width: 110, cellClass: "uc-num" },
    ],
    [lang],
  );

  const cols = useMemo<ColDef<Holding>[]>(
    () => [
      { field: "symbol", headerName: t(lang, "col.symbol"), width: 90, minWidth: 80, pinned: "left" },
      {
        field: "qty",
        headerName: t(lang, "col.qty"),
        width: 100,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) => formatQty(p.value as number | null | undefined, lang),
      },
      {
        field: "last_px",
        headerName: t(lang, "portfolio.lastPx"),
        width: 110,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) => formatPrice(p.value as string | null | undefined, lang),
      },
      {
        field: "mtm_vnd",
        headerName: t(lang, "portfolio.mtm"),
        width: 130,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) => formatVnd(p.value as string | null | undefined, lang),
      },
      {
        field: "weight",
        headerName: t(lang, "portfolio.weight"),
        width: 140,
        minWidth: 120,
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
        width: 110,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) => formatQty(p.value as number | null | undefined, lang),
      },
      {
        field: "unsettled_qty",
        headerName: t(lang, "portfolio.unsettled"),
        width: 150,
        minWidth: 140,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) => formatQty(p.value as number | null | undefined, lang),
      },
    ],
    [lang, warn, reject],
  );

  const calCols = useMemo<ColDef<SettleLot>[]>(
    () => [
      { field: "settle_on", headerName: t(lang, "col.date"), width: 110, cellClass: "uc-num" },
      { field: "symbol", headerName: t(lang, "col.symbol"), width: 80 },
      { field: "side", headerName: t(lang, "col.side"), width: 70 },
      {
        field: "qty",
        headerName: t(lang, "col.qty"),
        width: 90,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) => formatQty(p.value as number | null | undefined, lang),
      },
      { field: "trade_date", headerName: t(lang, "col.date"), width: 110, cellClass: "uc-num" },
    ],
    [lang],
  );

  const cash = d?.cash_vnd ?? d?.cash;

  return (
    <div className="uc-panel-stack" data-testid="portfolio-panel">
      <PanelTitleStrip
        lang={lang}
        title={t(lang, "nav.portfolio")}
        descKey="panel.desc.portfolio"
        quality={q.data?.body.quality}
        runId={q.data?.body.run_id}
        configHash={q.data?.body.engine_config_hash}
      />
      {q.isLoading ? <PanelState lang={lang} kind="loading" /> : null}
      <div
        style={{
          padding: "0 10px",
          fontFamily: "var(--font-mono)",
          fontSize: 12,
          display: "flex",
          gap: 16,
          flexWrap: "wrap",
        }}
      >
        <span>
          {t(lang, "portfolio.cash")}: {formatVnd(cash, lang)}
        </span>
        <span>
          {t(lang, "portfolio.nav")}: {formatVnd(d?.nav_vnd, lang)}
        </span>
        <span style={{ color: "var(--muted)", fontFamily: "var(--font-ui)" }}>
          {t(lang, "portfolio.weightLimits")}
        </span>
      </div>
      <div
        className="ag-theme-uc"
        style={{ flex: "0 0 auto", height: Math.min(24 + 22 * Math.max(holdings.length, 1) + 4, 160) }}
        data-testid="portfolio-holdings"
      >
        <AgGridReact<Holding>
          theme={theme}
          rowData={holdings}
          columnDefs={cols}
          defaultColDef={gridDefaultColDef}
          localeText={gridLocaleText(lang)}
          headerHeight={24}
          rowHeight={22}
          suppressHorizontalScroll={false}
          onFirstDataRendered={(e) => {
            e.api.autoSizeColumns(["weight", "symbol", "unsettled_qty"], false);
          }}
        />
      </div>
      <div
        className="uc-panel-grow"
        style={{ display: "flex", gap: 8, flex: "1 1 220px", minHeight: 0 }}
      >
        <div className="uc-chart-host">
          <ChartFrame
            lang={lang}
            title={t(lang, "portfolio.navHistory")}
            option={navOpt}
            fill
            exportName="portfolio-nav"
          />
        </div>
        <div className="uc-chart-host">
          <ChartFrame
            lang={lang}
            title={t(lang, "portfolio.weightHistory")}
            option={weightOpt}
            fill
            exportName="portfolio-weights"
          />
        </div>
      </div>
      <div style={{ display: "flex", gap: 8, flex: "0 1 28%", minHeight: 120 }}>
        <div style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", minHeight: 0 }}>
          <strong style={{ padding: "0 10px", fontFamily: "var(--font-ui)" }}>
            {t(lang, "portfolio.dailyPnl")}
          </strong>
          <div className="ag-theme-uc" style={{ flex: 1, minHeight: 80 }}>
            <AgGridReact
              theme={theme}
              rowData={a?.latest_pnl || []}
              columnDefs={pnlCols}
              defaultColDef={gridDefaultColDef}
              localeText={gridLocaleText(lang)}
              headerHeight={24}
              rowHeight={22}
              overlayNoRowsTemplate={`<span style="padding:8px;color:var(--muted)">${t(lang, "state.noData")}</span>`}
            />
          </div>
        </div>
        <div style={{ flex: 1.2, minWidth: 0, display: "flex", flexDirection: "column", minHeight: 0 }}>
          <strong style={{ padding: "0 10px", fontFamily: "var(--font-ui)" }}>
            {t(lang, "portfolio.cashLedger")}
          </strong>
          <div className="ag-theme-uc" style={{ flex: 1, minHeight: 80 }}>
            <AgGridReact
              theme={theme}
              rowData={(a?.cash_ledger || []).slice(-40)}
              columnDefs={ledgerCols}
              defaultColDef={gridDefaultColDef}
              localeText={gridLocaleText(lang)}
              headerHeight={24}
              rowHeight={22}
              overlayNoRowsTemplate={`<span style="padding:8px;color:var(--muted)">${t(lang, "state.noData")}</span>`}
            />
          </div>
        </div>
      </div>
      {cal.length ? (
        <>
          <strong style={{ padding: "0 10px", fontFamily: "var(--font-ui)" }}>
            {t(lang, "portfolio.settlementCal")}
          </strong>
          <div className="ag-theme-uc" style={{ height: Math.min(24 + 22 * cal.length + 4, 100) }}>
            <AgGridReact<SettleLot>
              theme={theme}
              rowData={cal}
              columnDefs={calCols}
              defaultColDef={gridDefaultColDef}
              localeText={gridLocaleText(lang)}
              headerHeight={24}
              rowHeight={22}
            />
          </div>
        </>
      ) : (
        <div className="uc-empty-one-line">{t(lang, "portfolio.settlementCal")}: {t(lang, "state.noData")}</div>
      )}
    </div>
  );
}
