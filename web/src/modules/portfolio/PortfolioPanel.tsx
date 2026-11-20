import { useQuery } from "@tanstack/react-query";
import { AgGridReact } from "ag-grid-react";
import type { ColDef } from "ag-grid-community";
import { apiGet } from "../../api/client";
import { PanelTitleStrip } from "../../components/PanelTitleStrip";
import { DisclaimerFooter } from "../../components/DisclaimerFooter";
import { PanelState } from "../../components/PanelState";
import { t } from "../../i18n";
import type { Lang } from "../../state/prefs";

export function PortfolioPanel({
  lang,
  date,
  refreshKey,
}: {
  lang: Lang;
  date: string;
  refreshKey: number;
}) {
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
  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%" }}>
      <PanelTitleStrip
        title={t(lang, "portfolio.title")}
        dateSlot={date}
        quality={q.data?.body.quality}
        runId={q.data?.body.run_id}
        configHash={q.data?.body.engine_config_hash}
      />
      {q.isLoading ? <PanelState lang={lang} kind="loading" /> : null}
      {q.isError ? <PanelState lang={lang} kind="error" /> : null}
      <pre style={{ padding: 8, fontFamily: "var(--font-mono)" }}>
        {JSON.stringify(
          {
            cash: d?.cash,
            settled: d?.settled,
            unsettled: d?.unsettled,
            reserves: d?.reserves,
          },
          null,
          2,
        )}
      </pre>
      <div className="ag-theme-alpine" style={{ height: 260 }}>
        <AgGridReact
          rowData={(d?.holdings as object[]) || []}
          columnDefs={[
            { field: "symbol", width: 90 },
            { field: "qty", width: 100 },
            { field: "qty_settled", width: 110 },
            { field: "avg_px", width: 100 },
          ] as ColDef[]}
          headerHeight={24}
          rowHeight={22}
        />
      </div>
      <DisclaimerFooter lang={lang} />
    </div>
  );
}
