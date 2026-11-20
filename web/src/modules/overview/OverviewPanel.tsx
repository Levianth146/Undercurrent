import { useQuery } from "@tanstack/react-query";
import { AgGridReact } from "ag-grid-react";
import type { ColDef } from "ag-grid-community";
import { ModuleRegistry, AllCommunityModule } from "ag-grid-community";
import { apiGet } from "../../api/client";
import { PanelTitleStrip } from "../../components/PanelTitleStrip";
import { DisclaimerFooter } from "../../components/DisclaimerFooter";
import { PanelState } from "../../components/PanelState";
import { t } from "../../i18n";
import type { Lang } from "../../state/prefs";
import { AlertsFeed } from "./AlertsFeed";
import "ag-grid-community/styles/ag-grid.css";
import "ag-grid-community/styles/ag-theme-alpine.css";

ModuleRegistry.registerModules([AllCommunityModule]);

export function OverviewPanel({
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
  const sessions = useQuery({
    queryKey: ["sessions", refreshKey],
    queryFn: () => apiGet<{ items?: unknown[] } | unknown[]>("/sessions"),
  });
  const dq = useQuery({
    queryKey: ["dq", date, refreshKey],
    queryFn: () => apiGet<Record<string, unknown>>(`/dq/${date}`),
  });

  const raw = sessions.data?.body.data;
  const rows = Array.isArray(raw)
    ? raw
    : Array.isArray((raw as { items?: unknown[] })?.items)
      ? (raw as { items: unknown[] }).items
      : [];

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%" }}>
      <PanelTitleStrip
        title={t(lang, "nav.overview")}
        dateSlot={`${date} ${slot}`}
        quality={sessions.data?.body.quality}
        runId={sessions.data?.body.run_id}
        configHash={sessions.data?.body.engine_config_hash}
        stageHint={sessions.data?.body.stage_hint}
        dqFlags={sessions.data?.body.dq_flags}
      />
      {sessions.isLoading ? <PanelState lang={lang} kind="loading" /> : null}
      {sessions.isError ? <PanelState lang={lang} kind="error" /> : null}
      <div className="ag-theme-alpine" style={{ height: 220, width: "100%" }}>
        <AgGridReact
          rowData={rows as object[]}
          columnDefs={[
            { field: "session_date", headerName: "date", width: 110 },
            { field: "ssi", width: 90 },
            { field: "ingest", width: 90 },
            { field: "engine", width: 90 },
            { field: "complete", width: 90 },
            { field: "quality", width: 100 },
          ] as ColDef[]}
          headerHeight={24}
          rowHeight={22}
          suppressCellFocus
        />
      </div>
      <div style={{ padding: 8, borderTop: "1px solid var(--grid)" }}>
        <strong>{t(lang, "overview.dq")}</strong>
        <pre style={{ margin: 0, fontFamily: "var(--font-mono)", whiteSpace: "pre-wrap" }}>
          {dq.data
            ? JSON.stringify(
                {
                  latency: (dq.data.body.data as { latency?: unknown })?.latency,
                  feed: (dq.data.body.data as { feed_reliability?: unknown })?.feed_reliability,
                  issues: (dq.data.body.data as { issues?: unknown })?.issues,
                },
                null,
                2,
              )
            : t(lang, "state.noData")}
        </pre>
      </div>
      <AlertsFeed lang={lang} date={date} slot={slot} refreshKey={refreshKey} />
      <DisclaimerFooter lang={lang} />
    </div>
  );
}
