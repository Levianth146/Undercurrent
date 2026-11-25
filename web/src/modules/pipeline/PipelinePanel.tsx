import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { AgGridReact } from "ag-grid-react";
import type { ColDef } from "ag-grid-community";
import { apiGet } from "../../api/client";
import { PanelTitleStrip } from "../../components/PanelTitleStrip";
import { PanelState } from "../../components/PanelState";
import { t } from "../../i18n";
import { gridLocaleText, stageLabel } from "../../i18n/labels";
import type { Lang } from "../../state/prefs";
import { buildGridTheme, gridDefaultColDef } from "../../theme/agGridTheme";
import { formatMarketTs } from "../../format/time";

type StageRow = {
  session_date?: string;
  stage?: string;
  status?: string;
  input_fingerprint?: string;
  finished_at?: string;
};

type PipelineData = {
  stage_runs?: StageRow[];
  last_ingest?: StageRow | null;
  engine_config_hash?: string | null;
  locks?: Record<string, string> | null;
};

export function PipelinePanel({ lang, refreshKey }: { lang: Lang; refreshKey: number }) {
  const theme = useMemo(() => buildGridTheme("quartz"), []);
  const q = useQuery({
    queryKey: ["pipeline", refreshKey],
    queryFn: () => apiGet<PipelineData>("/pipeline"),
  });
  const data = q.data?.body.data;
  const rows = data?.stage_runs || [];
  const locks = data?.locks || {};
  const lockRows = Object.entries(locks).map(([k, v]) => ({
    key: k,
    hash: typeof v === "string" ? v : JSON.stringify(v),
  }));

  const cols: ColDef<StageRow>[] = useMemo(
    () => [
      { field: "session_date", headerName: t(lang, "col.date"), width: 110 },
      { field: "stage", headerName: t(lang, "pipeline.stage"), width: 90 },
      {
        field: "status",
        headerName: t(lang, "pipeline.status"),
        width: 90,
        valueFormatter: (p) => stageLabel(lang, p.value),
      },
      {
        field: "input_fingerprint",
        headerName: t(lang, "pipeline.fingerprint"),
        flex: 1,
        valueFormatter: (p) => {
          const s = String(p.value || "");
          return s.length > 16 ? `${s.slice(0, 16)}…` : s || "—";
        },
        tooltipValueGetter: (p) => String(p.value || ""),
      },
      {
        field: "finished_at",
        headerName: t(lang, "pipeline.finished"),
        width: 150,
        valueFormatter: (p) => (p.value ? formatMarketTs(String(p.value)) : "—"),
      },
    ],
    [lang],
  );

  const lockCols: ColDef<{ key: string; hash: string }>[] = useMemo(
    () => [
      { field: "key", headerName: t(lang, "pipeline.lockKey"), width: 180 },
      {
        field: "hash",
        headerName: t(lang, "pipeline.lockHash"),
        flex: 1,
        valueFormatter: (p) => {
          const s = String(p.value || "");
          return s.length > 20 ? `${s.slice(0, 20)}…` : s || "—";
        },
        tooltipValueGetter: (p) => String(p.value || ""),
      },
    ],
    [lang],
  );

  return (
    <div className="uc-panel uc-panel-split" data-testid="pipeline-panel">
      <PanelTitleStrip
        lang={lang}
        title={t(lang, "nav.pipeline")}
        descKey="panel.desc.pipeline"
        quality={q.data?.body.quality}
        configHash={data?.engine_config_hash}
      />
      {q.isLoading ? <PanelState lang={lang} kind="loading" /> : null}
      {q.isError ? <PanelState lang={lang} kind="error" /> : null}
      {!q.isLoading && !q.isError ? (
        <div className="uc-pipeline-layout">
          <div className="uc-pipeline-meta" data-testid="pipeline-meta">
            <span>
              {t(lang, "context.hash")}:{" "}
              <code>{(data?.engine_config_hash || "").slice(0, 12) || "—"}</code>
            </span>
            <span>
              {t(lang, "context.freshness")}:{" "}
              {data?.last_ingest?.session_date || "—"}
            </span>
          </div>
          <div className="uc-pipeline-grids">
            <div className="ag-theme-uc" data-testid="pipeline-stage-grid" style={{ minHeight: 200 }}>
              <AgGridReact
                theme={theme}
                rowData={rows}
                columnDefs={cols}
                defaultColDef={gridDefaultColDef}
                localeText={gridLocaleText(lang)}
                getRowId={(p) => `${p.data.session_date}-${p.data.stage}`}
              />
            </div>
            <div className="ag-theme-uc" data-testid="pipeline-locks-grid" style={{ minHeight: 160 }}>
              <AgGridReact
                theme={theme}
                rowData={lockRows}
                columnDefs={lockCols}
                defaultColDef={gridDefaultColDef}
                localeText={gridLocaleText(lang)}
                getRowId={(p) => p.data.key}
              />
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
