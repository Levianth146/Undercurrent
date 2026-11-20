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
import { buildGridTheme, gridDefaultColDef } from "../../theme/agGridTheme";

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
        cash?: string;
        holdings?: object[];
        settled?: unknown;
        unsettled?: unknown;
        reserves?: unknown;
      }>(`/portfolio/sim_default?date=${date}`),
  });
  const d = q.data?.body.data;
  const cols = useMemo<ColDef[]>(
    () => [
      { field: "symbol", headerName: t(lang, "col.symbol"), width: 90, pinned: "left" },
      {
        field: "qty",
        headerName: t(lang, "col.qty"),
        width: 100,
        type: "rightAligned",
        cellClass: "uc-num",
      },
      {
        field: "qty_settled",
        headerName: "T+2",
        width: 110,
        type: "rightAligned",
        cellClass: "uc-num",
      },
      {
        field: "avg_px",
        headerName: t(lang, "col.price"),
        width: 100,
        type: "rightAligned",
        cellClass: "uc-num",
      },
    ],
    [lang],
  );
  const summary = [
    { metric: "Cash", value: formatVnd(d?.cash, lang) },
    { metric: "Settled", value: d?.settled != null ? String(d.settled) : "—" },
    { metric: "Unsettled T+2", value: d?.unsettled != null ? String(d.unsettled) : "—" },
    { metric: "Reserves", value: d?.reserves != null ? String(d.reserves) : "—" },
  ];
  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%" }}>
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
      <table style={{ margin: 8, borderCollapse: "collapse", fontFamily: "var(--font-mono)" }}>
        <tbody>
          {summary.map((r) => (
            <tr key={r.metric}>
              <td style={{ padding: "2px 8px 2px 0", color: "var(--muted)" }}>{r.metric}</td>
              <td style={{ padding: 2, textAlign: "right" }}>{r.value}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="ag-theme-uc" style={{ height: 260 }}>
        <AgGridReact
          theme={theme}
          rowData={(d?.holdings as object[]) || []}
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
