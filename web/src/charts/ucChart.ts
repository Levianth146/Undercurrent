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

/** Compact axis number: "1,8 tr" / "1.8M", "52,8 tỷ" / "52.8bn". */
export function compactAxisNumber(v: number, lang: CompactLang = "vi"): string {
  if (!Number.isFinite(v)) return "";
  const abs = Math.abs(v);
  const sign = v < 0 ? "-" : "";
  const loc = lang === "en" ? "en-US" : "vi-VN";
  const fmt = (n: number, d: number) =>
    n.toLocaleString(loc, { maximumFractionDigits: d, minimumFractionDigits: 0 });
  if (abs >= 1e12) {
    return lang === "en" ? `${sign}${fmt(abs / 1e12, 1)}T` : `${sign}${fmt(abs / 1e12, 1)} nghìn tỷ`;
  }
  if (abs >= 1e9) {
    return lang === "en" ? `${sign}${fmt(abs / 1e9, 1)}bn` : `${sign}${fmt(abs / 1e9, 1)} tỷ`;
  }
  if (abs >= 1e6) {
    return lang === "en" ? `${sign}${fmt(abs / 1e6, 1)}M` : `${sign}${fmt(abs / 1e6, 1)} tr`;
  }
  if (abs >= 1e3) {
    return lang === "en"
      ? `${sign}${fmt(abs / 1e3, 1)}k`
      : `${sign}${fmt(abs / 1e3, 1)} nghìn`;
  }
  if (abs >= 100 || Number.isInteger(v)) return `${sign}${fmt(abs, 0)}`;
  return `${sign}${fmt(abs, 1)}`;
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

export function timeDataZoom() {
  return [
    { type: "inside" as const, xAxisIndex: 0, filterMode: "none" as const },
    {
      type: "slider" as const,
      xAxisIndex: 0,
      height: 18,
      bottom: 4,
      borderColor: "var(--grid)",
      fillerColor: "rgba(31,95,153,0.15)",
      handleStyle: { color: "var(--accent)" },
      textStyle: { color: "var(--muted)", fontSize: 10 },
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
    bottom: opts?.bottom ?? 28,
    containLabel: true,
  };
}

/** Legend on its own top row — never overlaps the plot. */
export function chartLegend(colors: ChartColors, data?: string[]) {
  return {
    ...(data ? { data } : {}),
    top: 4,
    right: 8,
    textStyle: { color: colors.text, fontSize: 10 },
    itemWidth: 12,
    itemHeight: 8,
    padding: [0, 0, 4, 0],
  };
}

/** Axis label style with compact formatter (max ~6 ticks via splitNumber). */
export function valueAxisLabel(colors: ChartColors, lang: CompactLang = "vi") {
  return {
    color: colors.muted,
    fontSize: 10,
    hideOverlap: true,
    formatter: (v: number) => compactAxisNumber(v, lang),
  };
}

export function categoryAxisLabel(colors: ChartColors) {
  return { color: colors.muted, fontSize: 10, hideOverlap: true };
}

/** markLine / annotation label at the line end, inside margin, panel bg. */
export function markLineLabelStyle(colors: ChartColors) {
  return {
    show: true,
    position: "insideEndTop" as const,
    distance: 4,
    fontSize: 10,
    color: colors.text,
    backgroundColor: colors.panel,
    padding: [2, 4],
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
