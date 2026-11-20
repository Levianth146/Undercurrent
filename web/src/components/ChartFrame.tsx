import { useRef } from "react";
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
  group,
  onChartReady,
  onClick,
  exportName,
}: {
  lang: Lang;
  title: string;
  option: object;
  height?: number;
  /** Link cursor across charts in the same module. */
  group?: string;
  onChartReady?: (c: EChartsType) => void;
  onClick?: (params: { data?: unknown; componentType?: string; seriesType?: string }) => void;
  exportName?: string;
}) {
  const chartRef = useRef<EChartsType | null>(null);
  return (
    <div className="uc-panel-section" data-testid="chart-frame">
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
      <ReactECharts
        style={{ height }}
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
  );
}
