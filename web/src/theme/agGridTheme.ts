import { themeQuartz, themeAlpine, type Theme } from "ag-grid-community";

/** Quartz/Alpine theme params bound to Undercurrent CSS variables. */
function paramsFromCss(): Record<string, string | number> {
  const s = getComputedStyle(document.documentElement);
  const v = (name: string, fallback: string) => s.getPropertyValue(name).trim() || fallback;
  return {
    backgroundColor: v("--panel", "#f7f8f9"),
    foregroundColor: v("--text", "#1e2328"),
    borderColor: v("--grid", "#c9ced4"),
    headerBackgroundColor: v("--panel", "#f7f8f9"),
    oddRowBackgroundColor: v("--panel", "#f7f8f9"),
    rowHoverColor: v("--bg", "#e9ecef"),
    selectedRowBackgroundColor: v("--bg", "#e9ecef"),
    chromeBackgroundColor: v("--panel", "#f7f8f9"),
    accentColor: v("--accent", "#1f5f99"),
    fontFamily: v("--font-ui", "IBM Plex Sans, sans-serif"),
    fontSize: 12,
    headerFontSize: 12,
    headerFontWeight: 600,
    rowHeight: 22,
    headerHeight: 24,
    cellHorizontalPadding: 6,
    wrapperBorderRadius: 0,
    borderRadius: 0,
  };
}

export function buildGridTheme(variant: "quartz" | "alpine" = "quartz"): Theme {
  const base = variant === "alpine" ? themeAlpine : themeQuartz;
  return base.withParams(paramsFromCss());
}

export const gridDefaultColDef = {
  resizable: true,
  sortable: true,
  suppressMovable: false,
};
