import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { AgGridReact } from "ag-grid-react";
import type { ColDef, ICellRendererParams } from "ag-grid-community";
import { apiGet } from "../../api/client";
import { PanelTitleStrip } from "../../components/PanelTitleStrip";
import { PanelState } from "../../components/PanelState";
import { t } from "../../i18n";
import { gridLocaleText, stageLabel } from "../../i18n/labels";
import { moduleLabel } from "../../i18n/moduleLabels";
import type { Lang } from "../../state/prefs";
import { buildGridTheme, gridDefaultColDef } from "../../theme/agGridTheme";
import { shortHash } from "../../format/hash";
import { formatMarketTs } from "../../format/time";

type StageRow = {
  session_date?: string;
  stage?: string;
  status?: string;
  input_fingerprint?: string;
  finished_at?: string;
};

type LockRow = {
  kind: "config_hash" | "module_logic" | "bars" | "foreign_a" | "book_b" | "tca";
  ref: string | null;
  status: "match" | "mismatch" | "unknown";
  expected: string | null;
  actual: string | null;
};

type PipelineData = {
  stage_runs?: StageRow[];
  last_ingest?: StageRow | null;
  engine_config_hash?: string | null;
  locks?: LockRow[];
};

function dm(iso: string): string {
  return `${iso.slice(8, 10)}/${iso.slice(5, 7)}`;
}

function lockName(lang: Lang, r: LockRow): string {
  const base = t(lang, `pipeline.lock.${r.kind}`);
  if (!r.ref) return base;
  if (r.kind === "tca") return `${base} #${r.ref}`;
  if (r.kind === "module_logic") return `${base} · ${moduleLabel(lang, r.ref)}`;
  return `${t(lang, "pipeline.lock.session")} ${dm(r.ref)} · ${base}`;
}

function HashCell({ value, lang }: { value: string | null | undefined; lang: Lang }) {
  if (!value) return <span>—</span>;
  const short = shortHash(value);
  return (
    <span title={value}>
      <code>{short}</code>
      <button
        type="button"
        className="uc-copy-btn"
        data-testid="copy-hash"
        aria-label={t(lang, "pipeline.copy")}
        onClick={(e) => {
          e.stopPropagation();
          void navigator.clipboard?.writeText(value);
        }}
      >
        {t(lang, "pipeline.copy")}
      </button>
    </span>
  );
}

export function PipelinePanel({ lang, refreshKey }: { lang: Lang; refreshKey: number }) {
  const theme = useMemo(() => buildGridTheme("quartz"), []);
  const q = useQuery({
    queryKey: ["pipeline", refreshKey],
    queryFn: () => apiGet<PipelineData>("/pipeline"),
  });
  const data = q.data?.body.data;
  const rows = data?.stage_runs || [];
  const lockRows = data?.locks || [];
  const mismatches = lockRows.filter((r) => r.status === "mismatch").length;

  const cols: ColDef<StageRow>[] = useMemo(
    () => [
      { field: "session_date", headerName: t(lang, "col.date"), width: 110 },
      {
        field: "stage",
        headerName: t(lang, "pipeline.stage"),
        width: 120,
        valueFormatter: (p) => t(lang, `pipeline.stage.${String(p.value)}`),
      },
      {
        field: "status",
        headerName: t(lang, "pipeline.status"),
        width: 100,
        valueFormatter: (p) => stageLabel(lang, p.value),
      },
      {
        field: "input_fingerprint",
        headerName: t(lang, "pipeline.fingerprint"),
        width: 164,
        cellRenderer: (p: ICellRendererParams<StageRow>) => (
          <HashCell value={p.value as string | undefined} lang={lang} />
        ),
      },
      {
        field: "finished_at",
        headerName: t(lang, "pipeline.finished"),
        flex: 1,
        minWidth: 130,
        valueFormatter: (p) => {
          if (!p.value) return "—";
          const s = formatMarketTs(String(p.value));
          return `${dm(s)} ${s.slice(11, 19)}`;
        },
        tooltipValueGetter: (p) => (p.value ? formatMarketTs(String(p.value)) : ""),
      },
    ],
    [lang],
  );

  const lockCols: ColDef<LockRow>[] = useMemo(
    () => [
      {
        colId: "name",
        headerName: t(lang, "pipeline.lockName"),
        flex: 1,
        minWidth: 200,
        valueGetter: (p) => (p.data ? lockName(lang, p.data) : ""),
      },
      {
        field: "status",
        headerName: t(lang, "pipeline.lockResult"),
        width: 110,
        valueFormatter: (p) => t(lang, `pipeline.lockStatus.${String(p.value)}`),
        cellClassRules: { "uc-sev-reject": (p) => p.value === "mismatch" },
      },
      {
        field: "expected",
        headerName: t(lang, "pipeline.lockExpected"),
        width: 170,
        cellRenderer: (p: ICellRendererParams<LockRow>) => (
          <HashCell value={p.value as string | null} lang={lang} />
        ),
      },
      {
        field: "actual",
        headerName: t(lang, "pipeline.lockActual"),
        width: 170,
        cellRenderer: (p: ICellRendererParams<LockRow>) => (
          <HashCell value={p.value as string | null} lang={lang} />
        ),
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
        pending={q.isLoading}
      />
      {q.isLoading ? <PanelState lang={lang} kind="loading" /> : null}
      {q.isError ? <PanelState lang={lang} kind="error" /> : null}
      {!q.isLoading && !q.isError ? (
        <div className="uc-pipeline-layout">
          <div className="uc-pipeline-meta" data-testid="pipeline-meta">
            <span>
              {t(lang, "context.hash")}:{" "}
              <HashCell value={data?.engine_config_hash} lang={lang} />
            </span>
            <span>
              {t(lang, "context.freshness")}: {data?.last_ingest?.session_date || "—"}
            </span>
            <span data-testid="pipeline-lock-summary">
              {mismatches
                ? t(lang, "pipeline.lockSummaryBad").replace("{n}", String(mismatches))
                : t(lang, "pipeline.lockSummaryOk")}
            </span>
          </div>
          <div className="uc-pipeline-grids">
            <div className="ag-theme-uc" data-testid="pipeline-stage-grid" style={{ minHeight: 200 }}>
              <AgGridReact
                theme={theme}
                rowData={rows}
                columnDefs={cols}
                defaultColDef={gridDefaultColDef}
                key={lang} // AG Grid reads localeText only at creation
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
                key={lang} // AG Grid reads localeText only at creation
                localeText={gridLocaleText(lang)}
                getRowId={(p) => `${p.data.kind}-${p.data.ref ?? ""}`}
              />
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
