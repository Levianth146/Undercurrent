/** Shared ECharts option fragments — crosshair, mono tooltip, dataZoom, export. */

export type ChartColors = {
  text: string;
  muted: string;
  accent: string;
  up: string;
  down: string;
  warn: string;
  grid: string;
};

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
  };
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

export function exportChartPng(chart: { getDataURL?: (o: object) => string } | null, name: string) {
  if (!chart?.getDataURL) return;
  const url = chart.getDataURL({ type: "png", pixelRatio: 2, backgroundColor: "#fff" });
  const a = document.createElement("a");
  a.href = url;
  a.download = `${name}.png`;
  a.click();
}
