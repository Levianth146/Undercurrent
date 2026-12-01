import { useMemo } from "react";
import { AgGridReact } from "ag-grid-react";
import type { ColDef } from "ag-grid-community";
import { t } from "../../i18n";
import { gridLocaleText, reasonLabel, severityLabel } from "../../i18n/labels";
import type { Lang } from "../../state/prefs";
import { formatMeasured, formatThreshold } from "../../format/checkValue";
import { formatPct } from "../../format/pct";
import { formatPrice } from "../../format/price";
import { formatQty } from "../../format/qty";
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
  walkEmptyReason,
}: {
  lang: Lang;
  result: PretradeOut;
  /** Absent on the public read-only site: there is no submit button. */
  onSubmit?: () => void;
  submitDisabled?: boolean;
  /** Why no level was walked, shown instead of an empty grid. */
  walkEmptyReason?: string;
  /** left = summary+walk+submit; right = checks; all = legacy stacked */
  section?: "all" | "left" | "right";
}) {
  const theme = useMemo(() => buildGridTheme("quartz"), []);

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
      { field: "level", headerName: t(lang, "col.level"), flex: 0.6, minWidth: 48, type: "rightAligned", cellClass: "uc-num" },
      {
        field: "price",
        headerName: t(lang, "col.price"),
        flex: 1,
        minWidth: 84,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) => formatPrice(p.value as string | number | null | undefined, lang),
      },
      {
        field: "qty_visible",
        headerName: t(lang, "col.qtyVis"),
        flex: 1,
        minWidth: 70,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) => formatQty(p.value as number | null | undefined, lang),
      },
      {
        field: "qty_taken",
        headerName: t(lang, "col.qtyTaken"),
        flex: 1,
        minWidth: 70,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) => formatQty(p.value as number | null | undefined, lang),
      },
      {
        field: "cum_pct",
        headerName: t(lang, "col.cumPct"),
        flex: 1,
        minWidth: 74,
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
          <strong>{t(lang, "pretrade.walk")}</strong>
          {walkRows.length === 0 && walkEmptyReason ? (
            <p className="uc-public-note" role="status" data-testid="pretrade-walk-empty">
              {walkEmptyReason}
            </p>
          ) : (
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
                key={lang} // AG Grid reads localeText only at creation
                localeText={gridLocaleText(lang)}
              />
            </div>
          )}
          {onSubmit ? (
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
          ) : (
            <p className="uc-public-note" data-testid="pretrade-public-note">
              {t(lang, "public.noOrders")}
            </p>
          )}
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
              key={lang} // AG Grid reads localeText only at creation
              localeText={gridLocaleText(lang)}
              domLayout="normal"
            />
          </div>
        </>
      ) : null}
    </div>
  );
}
