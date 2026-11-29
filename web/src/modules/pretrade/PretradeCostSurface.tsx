import { useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import ReactECharts from "echarts-for-react";
import type { EChartsType } from "echarts";
import { apiGet } from "../../api/client";
import { t } from "../../i18n";
import type { Lang } from "../../state/prefs";
import { useChartColors, exportChartPng, registerChart } from "../../charts/ucChart";
import {
  buildGridHeatmapOption,
  buildSurface3DOption,
  loadEchartsGl,
  nearestGridIndex,
  pivotCostSurfaceCells,
} from "../../charts/surface3d";

type Cell = {
  notional_vnd?: string;
  rho?: number;
  impact_bps_lo?: number;
  impact_bps_hi?: number;
};

type SurfacePayload = {
  cells?: Cell[];
  axes?: { notional_vnd?: string[]; rho?: number[] };
};

type ViewMode = "2d" | "3d";

export function PretradeCostSurface({
  lang,
  symbol,
  side,
  asOf,
  currentNotional,
  currentRho: _currentRho,
}: {
  lang: Lang;
  symbol: string;
  side: string;
  asOf: string;
  currentNotional?: string | null;
  /** Kept for call-site compat; surface Y is ToD, not ρ (§C3). */
  currentRho?: string | number | null;
}) {
  void _currentRho;
  const [view, setView] = useState<ViewMode>("2d");
  const [glOk, setGlOk] = useState(false);
  const chartRef = useRef<EChartsType | null>(null);
  const colors = useChartColors();

  useEffect(() => {
    if (view !== "3d") return;
    let cancelled = false;
    void loadEchartsGl().then(() => {
      if (!cancelled) setGlOk(true);
    });
    return () => {
      cancelled = true;
    };
  }, [view]);

  const q = useQuery({
    queryKey: ["pretrade-cost-surface", symbol, side, asOf],
    queryFn: () =>
      apiGet<SurfacePayload>(
        `/pretrade/cost-surface?symbol=${encodeURIComponent(symbol)}&side=${encodeURIComponent(side)}&as_of=${encodeURIComponent(asOf)}`,
      ),
    enabled: !!symbol && !!asOf,
  });

  const grid = useMemo(
    () => pivotCostSurfaceCells(q.data?.body.data?.cells || [], false, lang),
    [q.data, lang],
  );

  const markPoints = useMemo(() => {
    const nTarget = currentNotional ? Number(currentNotional) : NaN;
    if (!Number.isFinite(nTarget)) return [];
    const d = q.data?.body.data as
      | { axes?: { notional_vnd?: string[]; tod?: string[] } }
      | undefined;
    const notionals = (d?.axes?.notional_vnd || []).map((n) => Number(n));
    if (!notionals.length || !grid.yLabels.length) return [];
    const xi = nearestGridIndex(notionals, nTarget);
    // Mark mid ToD row (impact is flat in Y)
    const yi = Math.floor(grid.yLabels.length / 2);
    if (xi < 0) return [];
    return [{ x: xi, y: yi, name: t(lang, "pretrade.currentOrder") }];
  }, [currentNotional, grid.yLabels.length, lang, q.data]);

  const option = useMemo(() => {
    if (!grid.xLabels.length || !grid.yLabels.length) {
      return { backgroundColor: "transparent", series: [] };
    }
    const common = {
      lang,
      colors,
      xName: t(lang, "pretrade.axisNotionalTy"),
      yName: t(lang, "pretrade.axisTod"),
      zName: t(lang, "pretrade.impactBps"),
      grid,
      zKind: "bps" as const,
      markPoints,
      visualMapVertical: true,
      centerAxisNames: true,
    };
    if (view === "3d" && glOk) {
      return buildSurface3DOption(common);
    }
    return buildGridHeatmapOption(common);
  }, [grid, colors, lang, markPoints, view, glOk]);

  const title = t(lang, "pretrade.costSurface");
  const showChart = view === "2d" || glOk;

  return (
    <div
      className="uc-chart-host uc-panel-section"
      data-testid="pretrade-cost-surface"
      style={{ flex: "1 0 220px", minHeight: 220 }}
    >
      <div className="uc-chart-toolbar">
        <span>{title}</span>
        <span style={{ display: "flex", gap: 8, alignItems: "center" }}>
          <button
            type="button"
            aria-pressed={view === "3d"}
            onClick={() => setView("3d")}
          >
            {t(lang, "pretrade.view3d")}
          </button>
          <button
            type="button"
            aria-pressed={view === "2d"}
            onClick={() => setView("2d")}
          >
            {t(lang, "pretrade.view2d")}
          </button>
          <button
            type="button"
            data-testid="chart-export-png"
            onClick={() => exportChartPng(chartRef.current, `pretrade-surface-${symbol}`)}
          >
            {t(lang, "chart.exportPng")}
          </button>
        </span>
      </div>
      <div className="uc-chart-body" style={{ flex: "1 1 auto", minHeight: 180, width: "100%" }}>
        {showChart ? (
          <ReactECharts
            key={view}
            style={{ height: "100%", width: "100%" }}
            notMerge
            option={option}
            onChartReady={(c: EChartsType) => {
              chartRef.current = c;
              registerChart(c);
              c.resize();
            }}
          />
        ) : (
          <div style={{ padding: 12, color: "var(--muted)", fontFamily: "var(--font-ui)" }}>
            {t(lang, "state.loading")}
          </div>
        )}
      </div>
    </div>
  );
}