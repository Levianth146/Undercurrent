import { AgGridReact } from "ag-grid-react";
import type { ColDef, ICellRendererParams } from "ag-grid-community";
import { useMemo } from "react";
import { t } from "../../i18n";
import { classLabel, gridLocaleText } from "../../i18n/labels";
import type { Lang } from "../../state/prefs";
import { MetricTip } from "../../components/MetricTip";
import { buildGridTheme, gridDefaultColDef } from "../../theme/agGridTheme";

export type ForeignRankRow = {
  rank?: number;
  symbol?: string;
  class?: string | null;
  s_pos?: number | null;
  s_neg?: number | null;
  abs_z?: number | null;
  z_a?: number | null;
  warmup?: boolean;
  quality_flags?: string[];
  open_alerts?: unknown[];
};

function ClassCell({ lang, value }: { lang: Lang; value?: string | null }) {
  const label = classLabel(lang, value);
  return (
    <span title={value || undefined} style={{ fontFamily: "var(--font-ui)" }}>
      {label}
    </span>
  );
}

function FlagTags({ row }: { row: ForeignRankRow }) {
  const tags: string[] = [];
  if (row.warmup) tags.push("warmup");
  for (const f of row.quality_flags || []) tags.push(String(f));
  if (!tags.length) return <span>—</span>;
  return (
    <span style={{ display: "flex", gap: 4, flexWrap: "wrap" }}>
      {tags.map((tag) => (
        <span
          key={tag}
          style={{
            borderLeft: "1px solid var(--muted)",
            paddingLeft: 4,
            color: "var(--muted)",
            fontSize: 11,
          }}
        >
          {tag}
        </span>
      ))}
    </span>
  );
}

export function ForeignRankingGrid({
  lang,
  rows,
  onSelect,
}: {
  lang: Lang;
  rows: ForeignRankRow[];
  onSelect?: (symbol: string) => void;
}) {
  const theme = useMemo(() => buildGridTheme("quartz"), []);
  const cols = useMemo<ColDef<ForeignRankRow>[]>(
    () => [
      {
        field: "rank",
        headerName: t(lang, "col.rank"),
        width: 64,
        type: "rightAligned",
        cellClass: "uc-num",
      },
      { field: "symbol", headerName: t(lang, "col.symbol"), width: 80, pinned: "left" },
      {
        field: "class",
        headerName: t(lang, "col.class"),
        flex: 1,
        minWidth: 140,
        cellRenderer: (p: ICellRendererParams<ForeignRankRow>) => (
          <ClassCell lang={lang} value={p.value as string | null} />
        ),
      },
      {
        field: "s_pos",
        headerName: t(lang, "col.sPos"),
        width: 96,
        type: "rightAligned",
        cellClass: "uc-num",
        headerComponentParams: { innerHeaderComponent: () => null },
        valueFormatter: (p) =>
          p.value == null || Number.isNaN(Number(p.value)) ? "—" : Number(p.value).toFixed(2),
      },
      {
        field: "s_neg",
        headerName: t(lang, "col.sNeg"),
        width: 96,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) =>
          p.value == null || Number.isNaN(Number(p.value)) ? "—" : Number(p.value).toFixed(2),
      },
      {
        field: "abs_z",
        headerName: t(lang, "col.absZ"),
        width: 80,
        type: "rightAligned",
        cellClass: "uc-num",
        valueGetter: (p) => p.data?.abs_z ?? (p.data?.z_a != null ? Math.abs(p.data.z_a) : null),
        valueFormatter: (p) =>
          p.value == null || Number.isNaN(Number(p.value)) ? "—" : Number(p.value).toFixed(2),
      },
      {
        colId: "flags",
        headerName: t(lang, "col.flags"),
        flex: 1,
        minWidth: 100,
        cellRenderer: (p: ICellRendererParams<ForeignRankRow>) =>
          p.data ? <FlagTags row={p.data} /> : null,
      },
    ],
    [lang],
  );

  return (
    <div style={{ height: "100%", display: "flex", flexDirection: "column" }}>
      <div style={{ padding: "2px 8px", color: "var(--muted)", fontSize: 11 }}>
        {t(lang, "foreign.ranking")}
        <MetricTip lang={lang} tipKey="tip.sPos" />
        <MetricTip lang={lang} tipKey="tip.sNeg" />
        <MetricTip lang={lang} tipKey="tip.absZ" />
      </div>
      <div className="ag-theme-uc" style={{ flex: 1, minHeight: 180 }} data-testid="foreign-ranking-grid">
        <AgGridReact<ForeignRankRow>
          theme={theme}
          rowData={rows}
          columnDefs={cols}
          defaultColDef={gridDefaultColDef}
          localeText={gridLocaleText(lang)}
          headerHeight={24}
          rowHeight={22}
          suppressCellFocus
          onRowClicked={(e) => {
            const sym = e.data?.symbol;
            if (sym && onSelect) onSelect(sym);
          }}
        />
      </div>
    </div>
  );
}
