import { useEffect, useRef } from "react";
import ReactECharts from "echarts-for-react";
import type { EChartsType } from "echarts";
import { t } from "../i18n";
import type { Lang } from "../state/prefs";
import { exportChartPng, registerChart } from "../charts/ucChart";

export function ChartFrame({
  lang,
  title,
  option,
  height = 220,
  fill = false,
  group,
  onChartReady,
  onClick,
  exportName,
  loading,
}: {
  lang: Lang;
  title: string;
  option: object;
  height?: number;
  /** Grow to fill parent (.uc-chart-fill); ignores fixed height. */
  fill?: boolean;
  /** Link cursor across charts in the same module. */
  group?: string;
  onChartReady?: (c: EChartsType) => void;
  onClick?: (params: { data?: unknown; componentType?: string; seriesType?: string }) => void;
  exportName?: string;
  loading?: boolean;
}) {
  const chartRef = useRef<EChartsType | null>(null);
  const wrapRef = useRef<HTMLDivElement | null>(null);

  const rootRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!fill) return;
    const targets = [wrapRef.current, rootRef.current].filter(Boolean) as HTMLElement[];
    if (!targets.length) return;
    const ro = new ResizeObserver(() => {
      chartRef.current?.resize();
    });
    for (const el of targets) ro.observe(el);
    // Initial resize after layout settles
    const t = window.setTimeout(() => chartRef.current?.resize(), 50);
    return () => {
      ro.disconnect();
      window.clearTimeout(t);
    };
  }, [fill]);

  return (
    <div
      ref={rootRef}
      className={fill ? "uc-panel-section uc-chart-fill" : "uc-panel-section"}
      data-testid="chart-frame"
      /* fill: frame ≥ 260 so canvas body (frame − toolbar) stays ≥ 220 */
      style={fill ? { flex: "1 0 260px", minHeight: 260, height: "100%" } : undefined}
    >
      <div className="uc-chart-toolbar">
        <span>{title}</span>
        <button
          type="button"
          data-testid="chart-export-png"
          onClick={() => exportChartPng(chartRef.current, exportName || title || "chart")}
        >
          {t(lang, "chart.exportPng")}
        </button>
      </div>
      <div
        ref={wrapRef}
        className={fill ? "uc-chart-body" : undefined}
        style={
          fill
            ? { flex: 1, minHeight: 220, width: "100%" }
            : { height, position: "relative" }
        }
      >
        {loading ? (
          <div className="uc-chart-loading" role="status">
            {t(lang, "state.loading")}
          </div>
        ) : null}
        <ReactECharts
          style={{ height: fill ? "100%" : height, width: "100%" }}
          notMerge
          option={option}
          onEvents={
            onClick
              ? {
                  click: (p: { data?: unknown; componentType?: string; seriesType?: string }) =>
                    onClick(p),
                }
              : undefined
          }
          onChartReady={(c: EChartsType) => {
            chartRef.current = c;
            registerChart(c);
            if (group && typeof c.group !== "undefined") {
              c.group = group;
            }
            onChartReady?.(c);
          }}
        />
      </div>
    </div>
  );
}
