import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { AgGridReact } from "ag-grid-react";
import type { ColDef } from "ag-grid-community";
import { apiGet } from "../../api/client";
import { PanelTitleStrip } from "../../components/PanelTitleStrip";
import { DisclaimerFooter } from "../../components/DisclaimerFooter";
import { PanelState } from "../../components/PanelState";
import { t } from "../../i18n";
import { gridLocaleText } from "../../i18n/labels";
import type { Lang } from "../../state/prefs";
import { formatVnd } from "../../format/vnd";
import { formatQty } from "../../format/qty";
import { buildGridTheme, gridDefaultColDef } from "../../theme/agGridTheme";

type Holding = {
  symbol?: string;
  qty?: number;
  qty_settled?: number;
  unsettled_qty?: number;
  avg_px?: string | null;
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
        holdings?: Holding[];
        positions?: Holding[];
        settled?: Record<string, number>;
        unsettled?: Record<string, number>;
        reserves?: { buy_cash_vnd?: string; sell_qty?: Record<string, number> };
      }>(`/portfolio/sim_default?date=${date}`),
  });
  const d = q.data?.body.data;
  const holdings = (d?.holdings || d?.positions || []) as Holding[];
  const cols = useMemo<ColDef[]>(
    () => [
      { field: "symbol", headerName: t(lang, "col.symbol"), width: 90, pinned: "left" },
      {
        field: "qty",
        headerName: t(lang, "col.qty"),
        width: 100,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) => formatQty(p.value as number | null | undefined, lang),
      },
      {
        field: "qty_settled",
        headerName: t(lang, "portfolio.settled"),
        width: 120,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) => formatQty(p.value as number | null | undefined, lang),
      },
      {
        field: "unsettled_qty",
        headerName: t(lang, "portfolio.unsettled"),
        width: 140,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) => formatQty(p.value as number | null | undefined, lang),
      },
    ],
    [lang],
  );
  const cash = d?.cash_vnd ?? d?.cash;
  const settledText = Object.entries(d?.settled || {})
    .map(([s, n]) => `${s} ${n}`)
    .join(" · ");
  const unsettledText = Object.entries(d?.unsettled || {})
    .map(([s, n]) => `${s} ${n}`)
    .join(" · ");
  const buyReserve = d?.reserves?.buy_cash_vnd;
  const sellRes = d?.reserves?.sell_qty
    ? Object.entries(d.reserves.sell_qty)
        .map(([s, n]) => `${s} ${n}`)
        .join(" · ")
    : "";

  const summary = [
    { metric: t(lang, "portfolio.cash"), value: formatVnd(cash, lang) },
    { metric: t(lang, "portfolio.settled"), value: settledText || "—" },
    { metric: t(lang, "portfolio.unsettled"), value: unsettledText || "—" },
    {
      metric: t(lang, "portfolio.buyReserve"),
      value: buyReserve && buyReserve !== "0" ? formatVnd(buyReserve, lang) : "—",
    },
    {
      metric: t(lang, "portfolio.reserves"),
      value: sellRes || "—",
    },
  ];
  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%" }} data-testid="portfolio-panel">
      <PanelTitleStrip
        lang={lang}
        title={t(lang, "portfolio.title")}
        descKey="panel.desc.portfolio"
        dateSlot={date}
        quality={q.data?.body.quality}
        runId={q.data?.body.run_id}
        configHash={q.data?.body.engine_config_hash}
      />
      {q.isLoading ? <PanelState lang={lang} kind="loading" /> : null}
      {q.isError ? <PanelState lang={lang} kind="error" /> : null}
      <table style={{ margin: 8, borderCollapse: "collapse" }}>
        <tbody>
          {summary.map((r) => (
            <tr key={r.metric}>
              <td style={{ padding: "2px 8px 2px 0", color: "var(--muted)", fontFamily: "var(--font-ui)" }}>
                {r.metric}
              </td>
              <td style={{ padding: 2, textAlign: "right", fontFamily: "var(--font-mono)" }}>{r.value}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="ag-theme-uc" style={{ height: 260 }}>
        <AgGridReact
          theme={theme}
          rowData={holdings}
          columnDefs={cols}
          defaultColDef={gridDefaultColDef}
          localeText={gridLocaleText(lang)}
          headerHeight={24}
          rowHeight={22}
        />
      </div>
      <DisclaimerFooter lang={lang} />
    </div>
  );
}
