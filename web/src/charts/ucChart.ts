/** Shared ECharts option fragments — crosshair, mono tooltip, dataZoom, export. */
import { useMemo, useSyncExternalStore } from "react";

export type ChartColors = {
  text: string;
  muted: string;
  accent: string;
  up: string;
  down: string;
  ref: string;
  warn: string;
  notice: string;
  grid: string;
  panel: string;
};

export type CompactLang = "vi" | "en";

export type AxisNumberKind = "price" | "index" | "vnd" | "volume" | "count" | "bps" | "pct" | "ratio";

/** Vertical space reserved under the plot for the time dataZoom slider + HH:mm labels. */
export const DATA_ZOOM_SLIDER_H = 28;
export const DATA_ZOOM_LABEL_H = 16;
export const DATA_ZOOM_PAD = 6;

export function dataZoomReserveBottom(): number {
  return DATA_ZOOM_SLIDER_H + DATA_ZOOM_LABEL_H + DATA_ZOOM_PAD;
}

function axisLocale(lang: CompactLang): string {
  return lang === "en" ? "en-US" : "vi-VN";
}

/** Unit string for a series (appended once by tooltip/legend formatters — never baked into series.name). */
export function axisUnit(kind: AxisNumberKind, lang: CompactLang = "vi"): string {
  switch (kind) {
    case "price":
    case "vnd":
      return "VND";
    case "volume":
      return lang === "en" ? "sh" : "CP";
    case "bps":
      return "bps";
    case "pct":
      return "%";
    case "index":
    case "count":
    case "ratio":
    default:
      return "";
  }
}

/** Strip a trailing parenthetical unit from an i18n label (e.g. "Giá (VND)" → "Giá"). */
export function bareSeriesName(label: string): string {
  return label.replace(/\s*\([^)]*\)\s*$/u, "").trim();
}

/** Axis tick formatter by semantic kind — no misleading compaction on prices/indices. */
export function formatAxisNumber(
  v: number,
  kind: AxisNumberKind,
  lang: CompactLang = "vi",
): string {
  if (!Number.isFinite(v)) return "";
  const loc = axisLocale(lang);

  if (kind === "price") {
    // VN equity prices are integer VND; round so crosshair matches tick precision.
    return new Intl.NumberFormat(loc, {
      maximumFractionDigits: 0,
      minimumFractionDigits: 0,
    }).format(Math.round(v));
  }

  if (kind === "index") {
    const frac = Number.isInteger(v) ? 0 : 2;
    return new Intl.NumberFormat(loc, {
      maximumFractionDigits: frac,
      minimumFractionDigits: frac,
    }).format(v);
  }

  if (kind === "bps" || kind === "pct" || kind === "ratio") {
    return new Intl.NumberFormat(loc, {
      maximumFractionDigits: 2,
      minimumFractionDigits: 2,
    }).format(v);
  }

  const compactKinds: AxisNumberKind[] = ["vnd", "volume", "count"];
  if (compactKinds.includes(kind)) {
    const sign = v < 0 ? "-" : "";
    const abs = Math.abs(v);
    const fmt = (n: number, d: number) =>
      n.toLocaleString(loc, { maximumFractionDigits: d, minimumFractionDigits: 0 });
    if (abs >= 1e12) {
      return lang === "en"
        ? `${sign}${fmt(abs / 1e12, 1)}T`
        : `${sign}${fmt(abs / 1e12, 1)} nghìn tỷ`;
    }
    if (abs >= 1e9) {
      return lang === "en" ? `${sign}${fmt(abs / 1e9, 1)}bn` : `${sign}${fmt(abs / 1e9, 1)} tỷ`;
    }
    if (abs >= 1e6) {
      return lang === "en" ? `${sign}${fmt(abs / 1e6, 1)}M` : `${sign}${fmt(abs / 1e6, 1)} tr`;
    }
    if (Number.isInteger(v) || abs >= 100) {
      return new Intl.NumberFormat(loc, {
        maximumFractionDigits: 0,
        minimumFractionDigits: 0,
      }).format(Math.round(v));
    }
    return new Intl.NumberFormat(loc, {
      maximumFractionDigits: 1,
      minimumFractionDigits: 0,
    }).format(v);
  }

  return String(v);
}

export function cssChartColors(): ChartColors {
  const g = (n: string, fb: string) => {
    if (typeof window === "undefined") return fb;
    return getComputedStyle(document.documentElement).getPropertyValue(n).trim() || fb;
  };
  return {
    text: g("--text", "#1e2328"),
    muted: g("--muted", "#5d6670"),
    accent: g("--accent", "#1f5f99"),
    up: g("--up", "#3fa66b"),
    down: g("--down", "#d0524b"),
    ref: g("--mk-ref", "#e6c34a"),
    warn: g("--warn", "#c9a227"),
    notice: g("--lv-notice", "#d9bf4e"),
    grid: g("--grid", "#c9ced4"),
    panel: g("--panel", "#f4f6f8"),
  };
}

function subscribeTheme(onChange: () => void): () => void {
  const mo = new MutationObserver(onChange);
  mo.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  return () => mo.disconnect();
}

const themeSnapshot = () => document.documentElement.getAttribute("data-theme") ?? "";

/** Chart colours that re-resolve when the theme changes (canvas cannot read CSS vars). */
export function useChartColors(): ChartColors {
  const theme = useSyncExternalStore(subscribeTheme, themeSnapshot, () => "");
  // eslint-disable-next-line react-hooks/exhaustive-deps -- theme is the cache key
  return useMemo(() => cssChartColors(), [theme]);
}

/** @deprecated Prefer formatAxisNumber(v, "vnd", lang). */
export function compactAxisNumber(v: number, lang: CompactLang = "vi"): string {
  return formatAxisNumber(v, "vnd", lang);
}

function pointerLabelBase(colors: ChartColors) {
  return {
    backgroundColor: colors.grid,
    color: colors.text,
    fontFamily: "IBM Plex Sans, sans-serif",
    fontSize: 11,
  };
}

/** HH:mm in Asia/Ho_Chi_Minh for time-axis / dataZoom labels. */
export function formatGmt7Hm(value: unknown): string {
  const n = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(n)) return "";
  const d = new Date(n);
  if (Number.isNaN(d.getTime())) return "";
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Ho_Chi_Minh",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).formatToParts(d);
  const g = (t: string) => parts.find((p) => p.type === t)?.value ?? "";
  return `${g("hour")}:${g("minute")}`;
}

/** @deprecated Use formatGmt7Hm — kept for callers/tests. */
export function formatDataZoomTimeLabel(value: number): string {
  return formatGmt7Hm(value);
}

export function timeAxisExtras(colors: ChartColors) {
  return {
    axisPointer: {
      type: "cross" as const,
      link: [{ xAxisIndex: "all" as const }],
      label: {
        ...pointerLabelBase(colors),
        formatter: (p: { value?: unknown } | unknown) => {
          const raw =
            p != null && typeof p === "object" && "value" in (p as object)
              ? (p as { value?: unknown }).value
              : p;
          return formatGmt7Hm(raw);
        },
      },
      lineStyle: { color: colors.muted, width: 1 },
      crossStyle: { color: colors.muted, width: 1 },
    },
  };
}

type TooltipParam = {
  seriesName?: string;
  value?: unknown;
  data?: unknown;
  marker?: string;
  axisValue?: unknown;
  axisValueLabel?: string;
};

function tooltipDatumValue(p: TooltipParam): number | null {
  const v = p.value ?? p.data;
  if (typeof v === "number") return v;
  if (Array.isArray(v) && v.length >= 2 && typeof v[1] === "number") return v[1];
  if (v != null && typeof v === "object" && "value" in v) {
    const inner = (v as { value: unknown }).value;
    if (typeof inner === "number") return inner;
    if (Array.isArray(inner) && typeof inner[1] === "number") return inner[1];
  }
  return null;
}

/**
 * Axis tooltip: series names stay bare; unit is appended once here.
 * `seriesKind` maps seriesName → AxisNumberKind for value + unit formatting.
 */
export function monoTooltip(
  colors: ChartColors,
  lang: CompactLang = "vi",
  seriesKind?: Record<string, AxisNumberKind>,
) {
  return {
    trigger: "axis" as const,
    axisPointer: { type: "cross" as const },
    // Keep tooltips inside the chart / viewport (heatmap top-edge clip).
    confine: true,
    appendToBody: true,
    backgroundColor: "var(--panel)",
    borderColor: colors.grid,
    textStyle: {
      color: colors.text,
      fontFamily: "IBM Plex Sans, sans-serif",
      fontSize: 11,
    },
    formatter: (params: TooltipParam | TooltipParam[]) => {
      const rows = Array.isArray(params) ? params : [params];
      if (!rows.length) return "";
      const head = formatGmt7Hm(rows[0]?.axisValue ?? rows[0]?.axisValueLabel);
      const lines = head ? [head] : [];
      for (const p of rows) {
        const name = bareSeriesName(String(p.seriesName || ""));
        if (!name || name === "markers") continue;
        const kind = seriesKind?.[p.seriesName || ""] ?? seriesKind?.[name] ?? "count";
        const num = tooltipDatumValue(p);
        if (num == null) continue;
        const formatted = formatAxisNumber(num, kind, lang);
        const unit = axisUnit(kind, lang);
        const suffix = unit ? ` ${unit}` : "";
        lines.push(`${p.marker || ""}${name}: ${formatted}${suffix}`);
      }
      return lines.join("<br/>");
    },
  };
}

function zoomToken(name: string, fallback: string): string {
  if (typeof window === "undefined") return fallback;
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim() || fallback;
}

/** Default grid L/R — must match timeDataZoom left/right (containLabel still on). */
export const CHART_GRID_LEFT = 48;
export const CHART_GRID_RIGHT = 48;

/** Slider dataZoom — fill/border/handle from CSS tokens; labels fully visible HH:mm GMT+7. */
export function timeDataZoom(opts?: { left?: number; right?: number; xAxisIndex?: number | number[] }) {
  const border = zoomToken("--zoom-border", "#5d6670");
  const fill = zoomToken("--zoom-fill", "rgba(31,95,153,0.28)");
  const handle = zoomToken("--zoom-handle", "#1f5f99");
  const text = zoomToken("--zoom-text", "#5d6670");
  const labelFormatter = (v: unknown) => formatGmt7Hm(v);
  const left = opts?.left ?? CHART_GRID_LEFT;
  const right = opts?.right ?? CHART_GRID_RIGHT;
  const xAxisIndex = opts?.xAxisIndex ?? 0;
  return [
    { type: "inside" as const, xAxisIndex, filterMode: "none" as const },
    {
      type: "slider" as const,
      xAxisIndex,
      height: DATA_ZOOM_SLIDER_H,
      // Sit above the HH:mm labels so they are not clipped / overlapping the next panel.
      bottom: DATA_ZOOM_PAD + DATA_ZOOM_LABEL_H,
      // Align with chartGrid left/right so the slider matches the plot width.
      left,
      right,
      showDetail: true,
      borderColor: border,
      fillerColor: fill,
      backgroundColor: "transparent",
      handleStyle: { color: handle, borderColor: border, borderWidth: 1 },
      moveHandleStyle: { color: handle },
      dataBackground: {
        lineStyle: { color: border, width: 1 },
        areaStyle: { color: fill },
      },
      selectedDataBackground: {
        lineStyle: { color: handle, width: 1 },
        areaStyle: { color: fill },
      },
      textStyle: { color: text, fontSize: 10, fontFamily: "IBM Plex Sans, sans-serif" },
      labelFormatter,
    },
  ];
}

/** Standard plot grid — containLabel keeps axes inside; bottom reserves dataZoom + labels. */
export function chartGrid(opts?: {
  left?: number;
  right?: number;
  top?: number;
  bottom?: number;
  containLabel?: boolean;
}) {
  return {
    left: opts?.left ?? CHART_GRID_LEFT,
    right: opts?.right ?? CHART_GRID_RIGHT,
    top: opts?.top ?? 36,
    bottom: opts?.bottom ?? dataZoomReserveBottom() + 8,
    containLabel: opts?.containLabel ?? true,
  };
}

/** Legend on its own top row (left) — never overlaps right-axis ticks/names. */
export function chartLegend(colors: ChartColors, data?: string[]) {
  return {
    ...(data ? { data } : {}),
    top: 4,
    left: 8,
    right: "auto" as const,
    textStyle: { color: colors.text, fontSize: 10 },
    itemWidth: 12,
    itemHeight: 8,
    padding: [0, 0, 4, 0],
  };
}

/** Keep auto-ticks from collapsing to identical labels after formatting. */
export function valueAxisMinInterval(kind: AxisNumberKind): number | undefined {
  if (kind === "price") return 1;
  if (kind === "index") return 0.01;
  if (kind === "bps" || kind === "pct" || kind === "ratio") return 0.01;
  return undefined;
}

/** Axis label style with kind-aware formatter (max ~6 ticks via splitNumber). */
export function valueAxisLabel(
  colors: ChartColors,
  lang: CompactLang = "vi",
  kind: AxisNumberKind = "vnd",
) {
  return {
    color: colors.muted,
    fontSize: 10,
    hideOverlap: true,
    formatter: (v: number) => formatAxisNumber(v, kind, lang),
  };
}

/** Spread onto a value yAxis: label + splitNumber + minInterval; never set name. */
export function valueAxis(
  colors: ChartColors,
  lang: CompactLang,
  kind: AxisNumberKind,
  extra?: Record<string, unknown>,
) {
  const minInterval = valueAxisMinInterval(kind);
  return {
    type: "value" as const,
    splitNumber: 5,
    axisLabel: valueAxisLabel(colors, lang, kind),
    axisPointer: {
      label: {
        ...pointerLabelBase(colors),
        formatter: (p: { value?: unknown } | unknown) => {
          const raw =
            p != null && typeof p === "object" && "value" in (p as object)
              ? (p as { value?: unknown }).value
              : p;
          const n = typeof raw === "number" ? raw : Number(raw);
          return formatAxisNumber(n, kind, lang);
        },
      },
    },
    ...(minInterval != null ? { minInterval } : {}),
    ...extra,
  };
}

export function categoryAxisLabel(colors: ChartColors) {
  return { color: colors.muted, fontSize: 10, hideOverlap: true };
}

/** markLine label in the right gutter (outside plot). Pair with chartGrid({ right: 96+ }). */
export function markLineLabelStyle(colors: ChartColors) {
  return {
    show: true,
    position: "end" as const,
    distance: [12, 0] as [number, number],
    align: "left" as const,
    verticalAlign: "middle" as const,
    fontSize: 10,
    color: colors.text,
    backgroundColor: colors.panel,
    padding: [2, 5],
    borderRadius: 2,
  };
}

/**
 * Expose a mounted chart on its DOM node: PNG export from the menu bar, and e2e checks of
 * canvas text and axis ranges. Every ECharts instance must be registered.
 */
export function registerChart(chart: { getDom: () => HTMLElement }): void {
  const dom = chart.getDom() as HTMLElement & { __ucEcharts?: unknown };
  dom.__ucEcharts = chart;
  dom.setAttribute("data-uc-echarts", "1");
}

export function exportChartPng(chart: { getDataURL?: (o: object) => string } | null, name: string) {
  if (!chart?.getDataURL) return;
  const url = chart.getDataURL({
    type: "png",
    pixelRatio: 2,
    backgroundColor: cssChartColors().panel,
  });
  const a = document.createElement("a");
  a.href = url;
  a.download = `${name}.png`;
  a.click();
}
