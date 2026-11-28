import { themeQuartz, themeAlpine, type Theme } from "ag-grid-community";

/** Params reference the tokens.css variables, so a live theme switch restyles every grid. */
const PARAMS = {
  backgroundColor: "var(--panel)",
  foregroundColor: "var(--text)",
  borderColor: "var(--grid)",
  headerBackgroundColor: "var(--raised)",
  headerTextColor: "var(--muted)",
  oddRowBackgroundColor: "var(--panel)",
  rowHoverColor: "var(--hover)",
  selectedRowBackgroundColor: "var(--hover)",
  chromeBackgroundColor: "var(--panel)",
  accentColor: "var(--accent)",
  // "inherit" keeps native scrollbars on the page's color-scheme (tokens.css).
  browserColorScheme: "inherit",
  fontFamily: "var(--font-ui)",
  fontSize: 12,
  headerFontSize: 12,
  headerFontWeight: 600,
  rowHeight: 28,
  headerHeight: 28,
  cellHorizontalPadding: 8,
  wrapperBorderRadius: 0,
  borderRadius: 4,
};

export function buildGridTheme(variant: "quartz" | "alpine" = "quartz"): Theme {
  const base = variant === "alpine" ? themeAlpine : themeQuartz;
  return base.withParams(PARAMS);
}

export const gridDefaultColDef = {
  resizable: true,
  sortable: true,
  suppressMovable: false,
};
