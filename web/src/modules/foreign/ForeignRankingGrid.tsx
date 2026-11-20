import { AgGridReact } from "ag-grid-react";
import type { ColDef, ICellRendererParams } from "ag-grid-community";
import { useMemo } from "react";
import { t } from "../../i18n";
import { gridLocaleText } from "../../i18n/labels";
import type { Lang } from "../../state/prefs";
import { InCellBar } from "../../components/InCellBar";
import { SeverityTag } from "../../components/SeverityTag";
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

function FlagTags({ row }: { row: ForeignRankRow }) {
  const tags: string[] = [];
  if (row.warmup) tags.push("warmup");
  for (const f of row.quality_flags || []) tags.push(String(f));
  if (!tags.length) return <span>—</span>;
  return (
    <span style={{ display: "flex", gap: 4, flexWrap: "wrap" }}>
      {tags.map((tag) => (
        <span key={tag} className="uc-severity-tag stale">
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
  const maxS = useMemo(() => {
    let m = 1;
    for (const r of rows) {
      m = Math.max(m, Math.abs(Number(r.s_pos) || 0), Math.abs(Number(r.s_neg) || 0));
    }
    return m;
  }, [rows]);
  const maxZ = useMemo(() => {
    let m = 1;
    for (const r of rows) {
      const z = r.abs_z ?? (r.z_a != null ? Math.abs(r.z_a) : 0);
      m = Math.max(m, Number(z) || 0);
    }
    return m;
  }, [rows]);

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
        colId: "flags",
        headerName: t(lang, "col.flags"),
        width: 88,
        minWidth: 72,
        cellRenderer: (p: ICellRendererParams<ForeignRankRow>) =>
          p.data ? <FlagTags row={p.data} /> : null,
      },
      {
        field: "class",
        headerName: t(lang, "col.class"),
        flex: 1,
        minWidth: 140,
        cellRenderer: (p: ICellRendererParams<ForeignRankRow>) => (
          <SeverityTag lang={lang} value={p.value as string | null} kind="class" />
        ),
      },
      {
        field: "s_pos",
        headerName: t(lang, "col.sPos"),
        width: 100,
        minWidth: 88,
        flex: 0,
        type: "rightAligned",
        cellClass: "uc-num",
        headerTooltip: t(lang, "tip.sPos"),
        cellRenderer: (p: ICellRendererParams<ForeignRankRow>) => {
          const v = p.value as number | null;
          const text =
            v == null || Number.isNaN(Number(v)) ? "—" : Number(v).toFixed(2);
          return <InCellBar value={v} max={maxS} text={text} tone="up" />;
        },
      },
      {
        field: "s_neg",
        headerName: t(lang, "col.sNeg"),
        width: 100,
        minWidth: 88,
        flex: 0,
        type: "rightAligned",
        cellClass: "uc-num",
        headerTooltip: t(lang, "tip.sNeg"),
        cellRenderer: (p: ICellRendererParams<ForeignRankRow>) => {
          const v = p.value as number | null;
          const text =
            v == null || Number.isNaN(Number(v)) ? "—" : Number(v).toFixed(2);
          return <InCellBar value={v} max={maxS} text={text} tone="down" />;
        },
      },
      {
        colId: "abs_z",
        headerName: t(lang, "col.absZ"),
        width: 100,
        minWidth: 90,
        flex: 0,
        type: "rightAligned",
        cellClass: "uc-num",
        valueGetter: (p) =>
          p.data?.abs_z ?? (p.data?.z_a != null ? Math.abs(p.data.z_a) : null),
        cellRenderer: (p: ICellRendererParams<ForeignRankRow>) => {
          const v = p.value as number | null;
          const text =
            v == null || Number.isNaN(Number(v)) ? "—" : Number(v).toFixed(2);
          return <InCellBar value={v} max={maxZ} text={text} tone="accent" />;
        },
      },
    ],
    [lang, maxS, maxZ],
  );

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%" }}>
      <div style={{ padding: "2px 8px", color: "var(--muted)", fontSize: 11 }}>
        {t(lang, "foreign.ranking")}
      </div>
      <div className="ag-theme-uc" style={{ flex: 1, minHeight: 180 }} data-testid="foreign-ranking-grid">
        <AgGridReact<ForeignRankRow>
          theme={theme}
          rowData={rows}
          columnDefs={cols}
          defaultColDef={{ ...gridDefaultColDef, flex: 0, resizable: true }}
          localeText={gridLocaleText(lang)}
          headerHeight={24}
          rowHeight={22}
          suppressHorizontalScroll={false}
          alwaysShowHorizontalScroll
          onFirstDataRendered={(e) => {
            e.api.autoSizeColumns(
              ["flags", "class", "s_pos", "s_neg", "abs_z", "symbol", "rank"],
              false,
            );
          }}
          onRowClicked={(e) => {
            const s = e.data?.symbol;
            if (s && onSelect) onSelect(s);
          }}
        />
      </div>
    </div>
  );
}
