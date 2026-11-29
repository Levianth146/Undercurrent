import { AgGridReact } from "ag-grid-react";
import type { ColDef, ICellRendererParams } from "ag-grid-community";
import { useMemo } from "react";
import { t } from "../../i18n";
import { gridLocaleText } from "../../i18n/labels";
import type { Lang } from "../../state/prefs";
import { InCellBar } from "../../components/InCellBar";
import { SeverityTag } from "../../components/SeverityTag";
import { buildGridTheme, gridDefaultColDef } from "../../theme/agGridTheme";
import { fitAgGridToViewport } from "../../utils/fitAgGrid";
import { displaySymbol } from "../../format/symbolDisplay";
import { flagLabel } from "./flagLabel";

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

function FlagTags({ lang, row }: { lang: Lang; row: ForeignRankRow }) {
  const tags: string[] = [];
  if (row.warmup) tags.push("warmup");
  for (const f of row.quality_flags || []) tags.push(String(f));
  if (!tags.length) return <span>—</span>;
  return (
    <span style={{ display: "flex", gap: 4, flexWrap: "wrap" }}>
      {tags.map((tag) => {
        const { label, tip } = flagLabel(lang, tag);
        return (
          <span key={tag} className="uc-severity-tag stale" title={tip}>
            {label}
          </span>
        );
      })}
    </span>
  );
}

export function ForeignRankingGrid({
  lang,
  rows,
  onSelect,
  loading,
}: {
  lang: Lang;
  rows: ForeignRankRow[];
  onSelect?: (symbol: string) => void;
  loading?: boolean;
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
  const anyClass = useMemo(
    () =>
      rows.some((r) => {
        const c = r.class;
        if (c == null) return false;
        const s = String(c).trim();
        return s !== "" && s !== "—" && s.toLowerCase() !== "null";
      }),
    [rows],
  );

  const cols = useMemo<ColDef<ForeignRankRow>[]>(
    () => {
      const out: ColDef<ForeignRankRow>[] = [
        {
          field: "symbol",
          headerName: t(lang, "col.symbol"),
          minWidth: 72,
          width: 72,
          flex: 0,
          pinned: "left",
          valueFormatter: (p) => displaySymbol(p.value as string),
        },
        {
          field: "rank",
          headerName: t(lang, "col.rank"),
          minWidth: 56,
          width: 64,
          flex: 0,
          type: "rightAligned",
          cellClass: "uc-num",
          headerClass: "ag-right-aligned-header",
        },
        {
          colId: "flags",
          headerName: t(lang, "col.flags"),
          minWidth: 120,
          flex: 1.2,
          cellRenderer: (p: ICellRendererParams<ForeignRankRow>) =>
            p.data ? <FlagTags lang={lang} row={p.data} /> : null,
        },
      ];
      if (anyClass) {
        out.push({
          field: "class",
          headerName: t(lang, "col.class"),
          flex: 1.4,
          minWidth: 140,
          cellRenderer: (p: ICellRendererParams<ForeignRankRow>) => (
            <SeverityTag lang={lang} value={p.value as string | null} kind="class" />
          ),
        });
      }
      out.push(
        {
          field: "s_pos",
          headerName: t(lang, "col.sPos"),
          minWidth: 88,
          flex: 1,
          type: "rightAligned",
          cellClass: "uc-num",
          headerTooltip: t(lang, "tip.sPos"),
          cellRenderer: (p: ICellRendererParams<ForeignRankRow>) => {
            const v = p.value as number | null;
            const text =
              v == null || Number.isNaN(Number(v))
                ? "—"
                : Number(v).toLocaleString(lang === "en" ? "en-US" : "vi-VN", {
                    minimumFractionDigits: 1,
                    maximumFractionDigits: 2,
                  });
            return <InCellBar value={v} max={maxS} text={text} tone="up" />;
          },
        },
        {
          field: "s_neg",
          headerName: t(lang, "col.sNeg"),
          minWidth: 88,
          flex: 1,
          type: "rightAligned",
          cellClass: "uc-num",
          headerTooltip: t(lang, "tip.sNeg"),
          cellRenderer: (p: ICellRendererParams<ForeignRankRow>) => {
            const v = p.value as number | null;
            const text =
              v == null || Number.isNaN(Number(v))
                ? "—"
                : Number(v).toLocaleString(lang === "en" ? "en-US" : "vi-VN", {
                    minimumFractionDigits: 1,
                    maximumFractionDigits: 2,
                  });
            return <InCellBar value={v} max={maxS} text={text} tone="down" />;
          },
        },
        {
          colId: "abs_z",
          headerName: t(lang, "col.absZ"),
          minWidth: 90,
          flex: 1,
          type: "rightAligned",
          cellClass: "uc-num",
          valueGetter: (p) =>
            p.data?.abs_z ?? (p.data?.z_a != null ? Math.abs(p.data.z_a) : null),
          cellRenderer: (p: ICellRendererParams<ForeignRankRow>) => {
            const v = p.value as number | null;
            const text =
              v == null || Number.isNaN(Number(v))
                ? "—"
                : Number(v).toLocaleString(lang === "en" ? "en-US" : "vi-VN", {
                    minimumFractionDigits: 1,
                    maximumFractionDigits: 2,
                  });
            return <InCellBar value={v} max={maxZ} text={text} tone="accent" />;
          },
        },
      );
      return out;
    },
    [lang, maxS, maxZ, anyClass],
  );

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%", width: "100%" }}>
      <div style={{ padding: "2px 8px", color: "var(--muted)", fontSize: 11 }}>
        <div>{t(lang, "foreign.ranking")}</div>
        <div style={{ marginTop: 2 }} data-testid="foreign-ranking-hint">
          {t(lang, "foreign.rankingHint")}
        </div>
      </div>
      <div
        className="ag-theme-uc"
        style={{ flex: 1, minHeight: 180, width: "100%" }}
        data-testid="foreign-ranking-grid"
      >
        <AgGridReact<ForeignRankRow>
          theme={theme}
          rowData={rows}
          loading={loading}
          columnDefs={cols}
          defaultColDef={{ ...gridDefaultColDef, resizable: true }}
          key={lang} // AG Grid reads localeText only at creation
          localeText={gridLocaleText(lang)}
          onGridSizeChanged={(e) => fitAgGridToViewport(e.api)}
          onFirstDataRendered={(e) => {
            fitAgGridToViewport(e.api);
            e.api.autoSizeColumns(["rank", "symbol"], false);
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
