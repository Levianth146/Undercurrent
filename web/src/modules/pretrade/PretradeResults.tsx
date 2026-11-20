import { useMemo } from "react";
import { AgGridReact } from "ag-grid-react";
import type { ColDef } from "ag-grid-community";
import { t } from "../../i18n";
import { gridLocaleText, severityLabel } from "../../i18n/labels";
import type { Lang } from "../../state/prefs";
import { formatBps } from "../../format/bps";
import { formatVnd } from "../../format/vnd";
import { MetricTip } from "../../components/MetricTip";
import { canSimSubmit } from "./submitGate";
import { buildGridTheme, gridDefaultColDef } from "../../theme/agGridTheme";

export type PretradeOut = {
  overall?: string;
  result_hash?: string;
  Q?: number;
  Q_vis?: number;
  pct_vis?: number;
  minutes?: number | null;
  days?: number | null;
  impact_bps?: [number, number];
  cost_vnd?: [string, string];
  walk_levels?: {
    level: number;
    price: string;
    qty_taken: number;
    qty_visible?: number;
    cum_pct?: number;
  }[];
  checks?: {
    name: string;
    severity: string;
    reason: string;
    measured?: string | number | null;
    threshold?: string | number | null;
  }[];
};

export function PretradeResults({
  lang,
  result,
  onSubmit,
}: {
  lang: Lang;
  result: PretradeOut;
  onSubmit: () => void;
}) {
  const theme = useMemo(() => buildGridTheme("quartz"), []);
  const qVisPct =
    result.pct_vis != null
      ? result.pct_vis
      : result.Q && result.Q > 0 && result.Q_vis != null
        ? (100 * result.Q_vis) / result.Q
        : null;

  let cum = 0;
  const walkRows = (result.walk_levels || []).map((lv) => {
    cum += lv.qty_taken;
    const pct = result.Q && result.Q > 0 ? (100 * cum) / result.Q : lv.cum_pct;
    return { ...lv, cum_pct: pct };
  });

  const walkCols = useMemo<ColDef[]>(
    () => [
      { field: "level", headerName: t(lang, "col.level"), width: 70, type: "rightAligned", cellClass: "uc-num" },
      { field: "price", headerName: t(lang, "col.price"), width: 110, type: "rightAligned", cellClass: "uc-num" },
      {
        field: "qty_visible",
        headerName: t(lang, "col.qtyVis"),
        width: 90,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) => (p.value == null ? "—" : String(p.value)),
      },
      {
        field: "qty_taken",
        headerName: t(lang, "col.qtyTaken"),
        width: 90,
        type: "rightAligned",
        cellClass: "uc-num",
      },
      {
        field: "cum_pct",
        headerName: t(lang, "col.cumPct"),
        width: 90,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) =>
          p.value == null || Number.isNaN(Number(p.value)) ? "—" : `${Number(p.value).toFixed(1)}%`,
      },
    ],
    [lang],
  );

  const checkCols = useMemo<ColDef[]>(
    () => [
      {
        field: "name",
        headerName: t(lang, "col.check"),
        width: 160,
        valueFormatter: (p) => String(p.value || "").replaceAll("_", " "),
      },
      {
        field: "severity",
        headerName: t(lang, "col.severity"),
        width: 90,
        valueFormatter: (p) => severityLabel(lang, p.value as string),
      },
      {
        field: "measured",
        headerName: t(lang, "col.measured"),
        width: 100,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) => (p.value == null || p.value === "" ? "—" : String(p.value)),
      },
      {
        field: "threshold",
        headerName: t(lang, "col.threshold"),
        width: 100,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) => (p.value == null || p.value === "" ? "—" : String(p.value)),
      },
      { field: "reason", headerName: t(lang, "col.reason"), flex: 1, minWidth: 160 },
    ],
    [lang],
  );

  return (
    <div style={{ padding: 8, flex: 1, overflow: "auto" }} data-testid="pretrade-results">
      <div style={{ marginBottom: 8 }}>
        <strong>{t(lang, "pretrade.summary")}</strong>
        <MetricTip lang={lang} tipKey="tip.impact" />
        <div style={{ fontFamily: "var(--font-mono)", marginTop: 4 }}>
          {severityLabel(lang, result.overall)} · Q {result.Q ?? "—"} · Q_vis {result.Q_vis ?? "—"}
          {qVisPct != null ? ` (${qVisPct.toFixed(1)}%)` : ""} · {t(lang, "pretrade.impact")} [
          {formatBps(result.impact_bps?.[0])}, {formatBps(result.impact_bps?.[1])}] ·{" "}
          {t(lang, "pretrade.cost")} {formatVnd(result.cost_vnd?.[0], lang)}–
          {formatVnd(result.cost_vnd?.[1], lang)} · {t(lang, "pretrade.minutes")}{" "}
          {result.minutes ?? "—"} · {t(lang, "pretrade.days")}{" "}
          {result.days != null ? Number(result.days).toFixed(2) : "—"}
        </div>
      </div>
      <strong>{t(lang, "pretrade.walk")}</strong>
      <div className="ag-theme-uc" style={{ height: 140, marginTop: 4 }}>
        <AgGridReact
          theme={theme}
          rowData={walkRows}
          columnDefs={walkCols}
          defaultColDef={gridDefaultColDef}
          localeText={gridLocaleText(lang)}
          headerHeight={24}
          rowHeight={22}
        />
      </div>
      <strong style={{ display: "block", marginTop: 8 }}>{t(lang, "pretrade.checks")}</strong>
      <div className="ag-theme-uc" style={{ height: 180, marginTop: 4 }}>
        <AgGridReact
          theme={theme}
          rowData={result.checks || []}
          columnDefs={checkCols}
          defaultColDef={gridDefaultColDef}
          localeText={gridLocaleText(lang)}
          headerHeight={24}
          rowHeight={22}
        />
      </div>
      <button
        type="button"
        className="primary"
        disabled={!canSimSubmit(result.overall)}
        onClick={onSubmit}
        style={{ marginTop: 8 }}
        data-testid="pretrade-submit"
      >
        {t(lang, "pretrade.submit")}
      </button>
    </div>
  );
}
