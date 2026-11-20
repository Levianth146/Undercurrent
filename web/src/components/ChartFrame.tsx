import { useEffect, useRef } from "react";
import ReactECharts from "echarts-for-react";
import type { EChartsType } from "echarts";
import { t } from "../i18n";
import type { Lang } from "../state/prefs";
import { exportChartPng } from "../charts/ucChart";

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
}) {
  const chartRef = useRef<EChartsType | null>(null);
  const wrapRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!fill || !wrapRef.current) return;
    const el = wrapRef.current;
    const ro = new ResizeObserver(() => {
      chartRef.current?.resize();
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, [fill]);

  return (
    <div
      className={fill ? "uc-panel-section uc-chart-fill" : "uc-panel-section"}
      data-testid="chart-frame"
      style={fill ? undefined : undefined}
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
      <div ref={wrapRef} className={fill ? "uc-chart-body" : undefined} style={fill ? undefined : { height }}>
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
