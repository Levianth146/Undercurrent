import { useMemo } from "react";
import { AgGridReact } from "ag-grid-react";
import type { ColDef } from "ag-grid-community";
import { t } from "../../i18n";
import { gridLocaleText, reasonLabel, severityLabel } from "../../i18n/labels";
import type { Lang } from "../../state/prefs";
import { formatBps } from "../../format/bps";
import { formatMeasured, formatThreshold } from "../../format/checkValue";
import { formatPct } from "../../format/pct";
import { formatPrice } from "../../format/price";
import { formatQty } from "../../format/qty";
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
    measured?: string | number | boolean | null | Record<string, number>;
    threshold?: string | number | boolean | null | Record<string, number>;
  }[];
};

export function PretradeResults({
  lang,
  result,
  onSubmit,
  submitDisabled = false,
  section = "all",
}: {
  lang: Lang;
  result: PretradeOut;
  onSubmit: () => void;
  submitDisabled?: boolean;
  /** left = summary+walk+submit; right = checks; all = legacy stacked */
  section?: "all" | "left" | "right";
}) {
  const theme = useMemo(() => buildGridTheme("quartz"), []);
  // API pct_vis is a fraction (0–1); display ×100
  const qVisPct =
    result.pct_vis != null
      ? Number(result.pct_vis) * (Math.abs(Number(result.pct_vis)) <= 1.5 ? 100 : 1)
      : result.Q && result.Q > 0 && result.Q_vis != null
        ? (100 * result.Q_vis) / result.Q
        : null;

  let cum = 0;
  const walkRows = (result.walk_levels || []).map((lv) => {
    cum += lv.qty_taken;
    const pct = result.Q && result.Q > 0 ? (100 * cum) / result.Q : lv.cum_pct;
    return { ...lv, cum_pct: pct };
  });

  const checkRows = (result.checks || []).map((c) => ({
    ...c,
    measured_fmt: formatMeasured(c.name, c.measured, lang),
    threshold_fmt: formatThreshold(c.name, c.threshold, lang),
    reason_fmt: reasonLabel(lang, c.name),
  }));

  const walkCols = useMemo<ColDef[]>(
    () => [
      { field: "level", headerName: t(lang, "col.level"), width: 70, type: "rightAligned", cellClass: "uc-num" },
      {
        field: "price",
        headerName: t(lang, "col.price"),
        width: 110,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) => formatPrice(p.value as string | number | null | undefined, lang),
      },
      {
        field: "qty_visible",
        headerName: t(lang, "col.qtyVis"),
        width: 90,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) => formatQty(p.value as number | null | undefined, lang),
      },
      {
        field: "qty_taken",
        headerName: t(lang, "col.qtyTaken"),
        width: 90,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) => formatQty(p.value as number | null | undefined, lang),
      },
      {
        field: "cum_pct",
        headerName: t(lang, "col.cumPct"),
        width: 90,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) =>
          p.value == null || Number.isNaN(Number(p.value))
            ? "—"
            : formatPct(Number(p.value), lang, { asFraction: false, digits: 1 }),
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
        field: "measured_fmt",
        headerName: t(lang, "col.measured"),
        width: 130,
        type: "rightAligned",
        cellClass: "uc-num",
        // Pre-formatted string — never pass boolean to AG Grid (checkbox cells)
        valueFormatter: (p) => (p.value == null || p.value === "" ? "—" : String(p.value)),
      },
      {
        field: "threshold_fmt",
        headerName: t(lang, "col.threshold"),
        flex: 1,
        minWidth: 160,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) => (p.value == null || p.value === "" ? "—" : String(p.value)),
      },
      {
        field: "reason_fmt",
        headerName: t(lang, "col.reason"),
        flex: 1,
        minWidth: 140,
      },
    ],
    [lang],
  );

  const showLeft = section === "all" || section === "left";
  const showRight = section === "all" || section === "right";

  const testId =
    section === "left"
      ? "pretrade-results-left"
      : section === "right"
        ? "pretrade-results-right"
        : "pretrade-results";

  return (
    <div style={{ padding: 8, flex: 1, overflow: "auto" }} data-testid={testId}>
      {showLeft ? (
        <>
          <div style={{ marginBottom: 8 }}>
            <strong>{t(lang, "pretrade.summary")}</strong>
            <MetricTip lang={lang} tipKey="tip.impact" />
            <div style={{ fontFamily: "var(--font-mono)", marginTop: 4 }}>
              {severityLabel(lang, result.overall)} · Q {formatQty(result.Q, lang)} · Q_vis{" "}
              {formatQty(result.Q_vis, lang)}
              {qVisPct != null
                ? ` ${formatPct(qVisPct, lang, { asFraction: false, digits: 2 })}`
                : ""}{" "}
              · {t(lang, "pretrade.impact")} [{formatBps(result.impact_bps?.[0])},{" "}
              {formatBps(result.impact_bps?.[1])}] · {t(lang, "pretrade.cost")}{" "}
              {formatVnd(result.cost_vnd?.[0], lang)}–{formatVnd(result.cost_vnd?.[1], lang)} ·{" "}
              {t(lang, "pretrade.minutes")} {result.minutes ?? "—"} · {t(lang, "pretrade.days")}{" "}
              {result.days != null ? Number(result.days).toFixed(2) : "—"}
            </div>
          </div>
          <strong>{t(lang, "pretrade.walk")}</strong>
          <div
            className="ag-theme-uc"
            style={{
              height: Math.max(160, 24 + 22 * Math.max(walkRows.length, 6) + 4),
              marginTop: 4,
            }}
            data-testid="pretrade-walk"
            data-uc-grid-min
          >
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
          <button
            type="button"
            className="primary"
            disabled={!canSimSubmit(result.overall) || submitDisabled}
            onClick={onSubmit}
            style={{ marginTop: 8 }}
            data-testid="pretrade-submit"
          >
            {t(lang, "pretrade.submit")}
          </button>
        </>
      ) : null}
      {showRight ? (
        <>
          <strong style={{ display: "block", marginTop: section === "all" ? 8 : 0 }}>
            {t(lang, "pretrade.checks")}
          </strong>
          <div
            className="ag-theme-uc"
            style={{
              height: Math.max(160, 24 + 22 * Math.max(checkRows.length, 6) + 4),
              marginTop: 4,
            }}
            data-testid="pretrade-checks"
            data-uc-grid-min
          >
            <AgGridReact
              theme={theme}
              rowData={checkRows}
              columnDefs={checkCols}
              defaultColDef={gridDefaultColDef}
              localeText={gridLocaleText(lang)}
              headerHeight={24}
              rowHeight={22}
              domLayout="normal"
            />
          </div>
        </>
      ) : null}
    </div>
  );
}
