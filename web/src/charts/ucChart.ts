/** Shared ECharts option fragments — crosshair, mono tooltip, dataZoom, export. */

export type ChartColors = {
  text: string;
  muted: string;
  accent: string;
  up: string;
  down: string;
  warn: string;
  grid: string;
  panel: string;
};

export type CompactLang = "vi" | "en";

export type AxisNumberKind = "price" | "index" | "vnd" | "volume" | "count" | "bps" | "pct" | "ratio";

function axisLocale(lang: CompactLang): string {
  return lang === "en" ? "en-US" : "vi-VN";
}

/** Axis tick formatter by semantic kind — no misleading compaction on prices/indices. */
export function formatAxisNumber(
  v: number,
  kind: AxisNumberKind,
  lang: CompactLang = "vi",
): string {
  if (!Number.isFinite(v)) return "";
  const loc = axisLocale(lang);

  if (kind === "price" || kind === "index") {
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
      }).format(v);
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
    warn: g("--warn", "#c9a227"),
    grid: g("--grid", "#c9ced4"),
    panel: g("--panel", "#f4f6f8"),
  };
}

/** @deprecated Prefer formatAxisNumber(v, "vnd", lang). */
export function compactAxisNumber(v: number, lang: CompactLang = "vi"): string {
  return formatAxisNumber(v, "vnd", lang);
}

export function timeAxisExtras(colors: ChartColors) {
  return {
    axisPointer: {
      type: "cross" as const,
      link: [{ xAxisIndex: "all" as const }],
      label: {
        backgroundColor: colors.grid,
        color: colors.text,
        fontFamily: "IBM Plex Mono, monospace",
        fontSize: 11,
      },
      lineStyle: { color: colors.muted, width: 1 },
      crossStyle: { color: colors.muted, width: 1 },
    },
  };
}

export function monoTooltip(colors: ChartColors) {
  return {
    trigger: "axis" as const,
    axisPointer: { type: "cross" as const },
    backgroundColor: "var(--panel)",
    borderColor: colors.grid,
    textStyle: {
      color: colors.text,
      fontFamily: "IBM Plex Mono, ui-monospace, monospace",
      fontSize: 11,
    },
  };
}

function zoomToken(name: string, fallback: string): string {
  if (typeof window === "undefined") return fallback;
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim() || fallback;
}

/** Short GMT+7 label for dataZoom slider ends — avoids clipped HH:MM:SS. */
export function formatDataZoomTimeLabel(value: number): string {
  if (!Number.isFinite(value)) return "";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return "";
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Ho_Chi_Minh",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).formatToParts(d);
  const g = (t: string) => parts.find((p) => p.type === t)?.value ?? "";
  const hm = `${g("hour")}:${g("minute")}`;
  const h = Number(g("hour"));
  const mi = Number(g("minute"));
  if (h === 0 && mi === 0) return `${g("day")}/${g("month")}`;
  if (h >= 9 && h < 15) return hm;
  return `${g("day")}/${g("month")} ${hm}`;
}

/** Slider dataZoom — fill/border/handle from CSS tokens (visible in classic + desk). */
export function timeDataZoom() {
  const border = zoomToken("--zoom-border", "#5d6670");
  const fill = zoomToken("--zoom-fill", "rgba(31,95,153,0.28)");
  const handle = zoomToken("--zoom-handle", "#1f5f99");
  const text = zoomToken("--zoom-text", "#5d6670");
  const labelFormatter = (v: number) => formatDataZoomTimeLabel(v);
  return [
    { type: "inside" as const, xAxisIndex: 0, filterMode: "none" as const },
    {
      type: "slider" as const,
      xAxisIndex: 0,
      height: 22,
      bottom: 6,
      left: 16,
      right: 16,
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
      textStyle: { color: text, fontSize: 10 },
      labelFormatter,
    },
  ];
}

/** Standard plot grid — containLabel keeps axes inside; top room for legend. */
export function chartGrid(opts?: {
  left?: number;
  right?: number;
  top?: number;
  bottom?: number;
}) {
  return {
    left: opts?.left ?? 12,
    right: opts?.right ?? 12,
    top: opts?.top ?? 36,
    bottom: opts?.bottom ?? 52,
    containLabel: true,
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

export function exportChartPng(chart: { getDataURL?: (o: object) => string } | null, name: string) {
  if (!chart?.getDataURL) return;
  const url = chart.getDataURL({ type: "png", pixelRatio: 2, backgroundColor: "#fff" });
  const a = document.createElement("a");
  a.href = url;
  a.download = `${name}.png`;
  a.click();
}