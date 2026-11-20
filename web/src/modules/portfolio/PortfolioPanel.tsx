import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { AgGridReact } from "ag-grid-react";
import type { ColDef, ICellRendererParams } from "ag-grid-community";
import { apiGet } from "../../api/client";
import { PanelTitleStrip } from "../../components/PanelTitleStrip";
import { PanelState } from "../../components/PanelState";
import { InCellBar } from "../../components/InCellBar";
import { t } from "../../i18n";
import { gridLocaleText } from "../../i18n/labels";
import type { Lang } from "../../state/prefs";
import { formatVnd } from "../../format/vnd";
import { formatQty } from "../../format/qty";
import { formatPrice } from "../../format/price";
import { formatPct } from "../../format/pct";
import { buildGridTheme, gridDefaultColDef } from "../../theme/agGridTheme";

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
          const tone =
            w != null && w >= reject ? "down" : w != null && w >= warn ? "warn" : "accent";
          return <InCellBar value={w} max={reject} text={text} tone={tone} />;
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
        width: 120,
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
      <div className="ag-theme-uc" style={{ height: 220 }} data-testid="portfolio-holdings">
        <AgGridReact<Holding>
          theme={theme}
          rowData={holdings}
          columnDefs={cols}
          defaultColDef={gridDefaultColDef}
          localeText={gridLocaleText(lang)}
          headerHeight={24}
          rowHeight={22}
          onFirstDataRendered={(e) => {
            e.api.autoSizeColumns(["weight", "symbol"], false);
          }}
        />
      </div>
      <strong style={{ padding: "0 10px", fontFamily: "var(--font-ui)" }}>
        {t(lang, "portfolio.settlementCal")}
      </strong>
      <div className="ag-theme-uc" style={{ height: Math.min(24 + 22 * Math.max(cal.length, 1) + 4, 160) }}>
        <AgGridReact<SettleLot>
          theme={theme}
          rowData={cal}
          columnDefs={calCols}
          defaultColDef={gridDefaultColDef}
          localeText={gridLocaleText(lang)}
          headerHeight={24}
          rowHeight={22}
          overlayNoRowsTemplate={`<span style="padding:8px;color:var(--muted)">${t(lang, "state.noData")}</span>`}
        />
      </div>
    </div>
  );
}
