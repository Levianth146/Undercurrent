/** Lazy echarts-gl + 3D surface / 2D heatmap option builders — CSS tokens via ucChart. */

import type { CompactLang } from "./ucChart";
import {
  categoryAxisLabel,
  chartGrid,
  cssChartColors,
  formatAxisNumber,
  type ChartColors,
} from "./ucChart";

let glReady: Promise<void> | null = null;

/** Dynamic import; registers echarts-gl extensions once per page. */
export function loadEchartsGl(): Promise<void> {
  if (!glReady) {
    glReady = import("echarts-gl").then(() => undefined);
  }
  return glReady;
}

export type Grid2D = {
  xLabels: string[];
  yLabels: string[];
  /** Row-major [y][x] or flat [y * xCount + x] — use `rowMajor: true` for [y][x]. */
  values: number[][];
  xNumeric?: number[];
  yNumeric?: number[];
};

export type GridHeatmapOpts = {
  lang: CompactLang;
  colors?: ChartColors;
  title?: string;
  xName?: string;
  yName?: string;
  zName?: string;
  grid: Grid2D;
  zKind?: "bps" | "qty" | "count";
  markPoints?: { x: number; y: number; name?: string }[];
  /** Right-side vertical scale; default horizontal strip along bottom. */
  visualMapVertical?: boolean;
  /** Centre both axis titles in reserved margins (containLabel does not reserve titles). */
  centerAxisNames?: boolean;
  /** Override category X axis labels (e.g. time strip). */
  xAxisLabel?: Record<string, unknown>;
};

export type Surface3DOpts = {
  lang: CompactLang;
  colors?: ChartColors;
  xName?: string;
  yName?: string;
  zName?: string;
  grid: Grid2D;
  zKind?: "bps" | "qty" | "count";
  markPoints?: { x: number; y: number; z?: number; name?: string }[];
};

function heatmapFlat(grid: Grid2D): [number, number, number | "-"][] {
  const out: [number, number, number | "-"][] = [];
  for (let yi = 0; yi < grid.yLabels.length; yi++) {
    const row = grid.values[yi] || [];
    for (let xi = 0; xi < grid.xLabels.length; xi++) {
      const v = row[xi];
      out.push([xi, yi, v != null && Number.isFinite(v) ? v : "-"]);
    }
  }
  return out;
}

function zExtent(grid: Grid2D): { min: number; max: number } {
  let min = Infinity;
  let max = -Infinity;
  for (const row of grid.values) {
    for (const v of row) {
      if (v == null || !Number.isFinite(v)) continue;
      min = Math.min(min, v);
      max = Math.max(max, v);
    }
  }
  if (!Number.isFinite(min)) return { min: 0, max: 1 };
  if (min === max) return { min, max: min + 1 };
  return { min, max };
}

function visualMapColors(colors: ChartColors): string[] {
  return [colors.panel, colors.accent, colors.warn];
}

export function buildGridHeatmapOption(opts: GridHeatmapOpts): object {
  const colors = opts.colors ?? cssChartColors();
  const { min, max } = zExtent(opts.grid);
  const zFmt = (v: number) =>
    formatAxisNumber(v, opts.zKind === "bps" ? "bps" : opts.zKind === "qty" ? "volume" : "count", opts.lang);

  const scatter =
    opts.markPoints && opts.markPoints.length
      ? [
          {
            name: "markers",
            type: "scatter" as const,
            data: opts.markPoints.map((m) => ({
              value: [m.x, m.y],
              name: m.name,
              symbolSize: 10,
              itemStyle: { color: colors.warn, borderColor: colors.text, borderWidth: 1 },
            })),
            z: 5,
          },
        ]
      : [];

  const centered = (nameGap: number) =>
    opts.centerAxisNames ? { nameLocation: "middle" as const, nameGap } : {};

  const visualMap = opts.visualMapVertical
    ? {
        min,
        max,
        calculable: true,
        orient: "vertical" as const,
        right: 2,
        top: "middle",
        itemWidth: 10,
        itemHeight: 96,
        inRange: { color: visualMapColors(colors) },
        text: opts.zKind === "bps" ? ["bps", ""] : undefined,
        textStyle: { color: colors.muted, fontSize: 10 },
        formatter: (v: number) => zFmt(v),
      }
    : {
        min,
        max,
        calculable: true,
        orient: "horizontal" as const,
        left: "center",
        bottom: 4,
        inRange: { color: visualMapColors(colors) },
        textStyle: { color: colors.muted, fontSize: 10 },
        formatter: (v: number) => zFmt(v),
      };

  return {
    backgroundColor: "transparent",
    animation: false,
    grid: {
      ...chartGrid({ bottom: opts.visualMapVertical ? 28 : 48, right: opts.visualMapVertical ? 56 : 12 }),
      ...(opts.centerAxisNames ? { left: 22 } : {}),
      top: 8,
    },
    tooltip: {
      position: "top",
      confine: true,
      appendToBody: true,
      backgroundColor: colors.panel,
      borderColor: colors.grid,
      textStyle: {
        color: colors.text,
        fontFamily: "IBM Plex Sans, sans-serif",
        fontSize: 11,
      },
      formatter: (p: { data?: number[] | { value?: number[] }; seriesType?: string; name?: string }) => {
        const raw = Array.isArray(p.data) ? p.data : p.data?.value;
        if (!raw) return "";
        const xi = Number(raw[0]);
        const yi = Number(raw[1]);
        const xL = opts.grid.xLabels[xi] ?? String(xi);
        const yL = opts.grid.yLabels[yi] ?? String(yi);
        const z = raw[2];
        if (p.seriesType === "scatter") return `${p.name ?? ""}<br/>${xL} · ${yL}`;
        return `${xL}<br/>${yL}<br/>${opts.zName ?? ""}: ${zFmt(Number(z))}`;
      },
    },
    xAxis: {
      type: "category",
      data: opts.grid.xLabels,
      name: opts.xName,
      ...centered(22),
      nameTextStyle: { color: colors.muted, fontSize: 10 },
      splitArea: { show: true },
      axisLabel: opts.xAxisLabel ?? categoryAxisLabel(colors),
    },
    yAxis: {
      type: "category",
      data: opts.grid.yLabels,
      name: opts.yName,
      ...centered(40),
      nameTextStyle: { color: colors.muted, fontSize: 10 },
      splitArea: { show: true },
      axisLabel: categoryAxisLabel(colors),
    },
    visualMap,
    series: [
      {
        name: opts.zName,
        type: "heatmap",
        data: heatmapFlat(opts.grid),
        emphasis: { itemStyle: { borderColor: colors.text, borderWidth: 1 } },
      },
      ...scatter,
    ],
  };
}

function surfaceData(grid: Grid2D): number[][] {
  const pts: number[][] = [];
  for (let yi = 0; yi < grid.yLabels.length; yi++) {
    const row = grid.values[yi] || [];
    for (let xi = 0; xi < grid.xLabels.length; xi++) {
      const z = row[xi];
      if (z == null || !Number.isFinite(z)) continue;
      const x = grid.xNumeric?.[xi] ?? xi;
      const y = grid.yNumeric?.[yi] ?? yi;
      pts.push([x, y, z]);
    }
  }
  return pts;
}

export function buildSurface3DOption(opts: Surface3DOpts): object {
  const colors = opts.colors ?? cssChartColors();
  const { min, max } = zExtent(opts.grid);
  const zFmt = (v: number) =>
    formatAxisNumber(v, opts.zKind === "bps" ? "bps" : opts.zKind === "qty" ? "volume" : "count", opts.lang);

  const markSeries =
    opts.markPoints && opts.markPoints.length
      ? [
          {
            type: "scatter3D" as const,
            data: opts.markPoints.map((m) => [
              opts.grid.xNumeric?.[m.x] ?? m.x,
              opts.grid.yNumeric?.[m.y] ?? m.y,
              m.z ?? max,
            ]),
            symbolSize: 8,
            itemStyle: { color: colors.warn },
            label: { show: false },
          },
        ]
      : [];

  return {
    backgroundColor: "transparent",
    animation: false,
    tooltip: {
      confine: true,
      appendToBody: true,
      backgroundColor: colors.panel,
      borderColor: colors.grid,
      textStyle: {
        color: colors.text,
        fontFamily: "IBM Plex Sans, sans-serif",
        fontSize: 11,
      },
    },
    visualMap: {
      show: true,
      min,
      max,
      dimension: 2,
      inRange: { color: visualMapColors(colors) },
      textStyle: { color: colors.muted, fontSize: 10 },
      formatter: (v: number) => zFmt(v),
    },
    xAxis3D: {
      type: opts.grid.xNumeric ? ("value" as const) : ("category" as const),
      name: opts.xName,
      nameTextStyle: { color: colors.muted, fontSize: 10 },
      axisLabel: { color: colors.muted, fontSize: 9 },
      ...(opts.grid.xNumeric ? { min: "dataMin", max: "dataMax" } : { data: opts.grid.xLabels }),
    },
    yAxis3D: {
      type: opts.grid.yNumeric ? ("value" as const) : ("category" as const),
      name: opts.yName,
      nameTextStyle: { color: colors.muted, fontSize: 10 },
      axisLabel: { color: colors.muted, fontSize: 9 },
      ...(opts.grid.yNumeric ? { min: "dataMin", max: "dataMax" } : { data: opts.grid.yLabels }),
    },
    zAxis3D: {
      type: "value" as const,
      name: opts.zName,
      nameTextStyle: { color: colors.muted, fontSize: 10 },
      axisLabel: { color: colors.muted, fontSize: 9 },
    },
    grid3D: {
      boxWidth: 120,
      boxDepth: 80,
      boxHeight: 60,
      viewControl: {
        projection: "perspective",
        autoRotate: false,
        distance: 180,
      },
      light: {
        main: { intensity: 1.1, shadow: false },
        ambient: { intensity: 0.45 },
      },
    },
    series: [
      {
        type: "surface",
        wireframe: { show: false },
        shading: "color",
        data: surfaceData(opts.grid),
      },
      ...markSeries,
    ],
  };
}

/** Pivot API cells into a 2D grid (y = time-of-day or rho, x = notional). */
function compactNotionalAxisLabel(notionalVnd: string, lang: CompactLang): string {
  const ty = Number(notionalVnd) / 1e9;
  if (!Number.isFinite(ty)) return notionalVnd;
  const loc = lang === "en" ? "en-US" : "vi-VN";
  const s = ty.toLocaleString(loc, { maximumFractionDigits: ty < 10 ? 1 : 0 });
  return lang === "en" ? `${s} bn` : `${s} tỷ`;
}

export function pivotCostSurfaceCells(
  cells: {
    notional_vnd?: string;
    tod?: string;
    rho?: number;
    impact_bps_hi?: number;
    impact_bps_lo?: number;
  }[],
  useMidImpact = false,
  lang: CompactLang = "vi",
): Grid2D {
  const notionals = [
    ...new Set(cells.map((c) => c.notional_vnd).filter((n): n is string => n != null && n !== "")),
  ].sort((a, b) => Number(a) - Number(b));
  // Prefer time-of-day axis (FORMULAS §C3 UI); fall back to ρ for legacy payloads.
  const tods = [
    ...new Set(cells.map((c) => c.tod).filter((t): t is string => !!t)),
  ];
  const useTod = tods.length > 0;
  const yKeys: (string | number)[] = useTod
    ? tods
    : ([
        ...new Set(cells.map((c) => c.rho).filter((r) => r != null)),
      ].sort((a, b) => Number(a) - Number(b)) as number[]);
  const key = (n: string, y: string | number) => `${n}|${y}`;
  const map = new Map<string, number>();
  for (const c of cells) {
    const n = c.notional_vnd;
    const y = useTod ? c.tod : c.rho;
    if (n == null || y == null) continue;
    const lo = c.impact_bps_lo ?? 0;
    const hi = c.impact_bps_hi ?? lo;
    const z = useMidImpact ? (lo + hi) / 2 : hi;
    map.set(key(n, y), z);
  }
  const xNumeric = notionals.map((n) => Math.log10(Math.max(Number(n), 1)));
  const xLabels = notionals.map((n) => compactNotionalAxisLabel(n, lang));
  const yLabels = yKeys.map((y) => String(y));
  const yNumeric = yKeys.map((_, i) => i);
  const values = yKeys.map((y) => notionals.map((n) => map.get(key(n, y)) ?? NaN));
  return { xLabels, yLabels, values, xNumeric, yNumeric };
}

export function nearestGridIndex(sorted: number[], target: number): number {
  if (!sorted.length || !Number.isFinite(target)) return -1;
  let best = 0;
  let bestD = Infinity;
  for (let i = 0; i < sorted.length; i++) {
    const d = Math.abs(sorted[i]! - target);
    if (d < bestD) {
      bestD = d;
      best = i;
    }
  }
  return best;
}