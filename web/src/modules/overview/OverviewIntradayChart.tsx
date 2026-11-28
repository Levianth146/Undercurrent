import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiGet } from "../../api/client";
import { ChartFrame } from "../../components/ChartFrame";
import { t } from "../../i18n";
import type { Lang } from "../../state/prefs";
import {
  categoryAxisLabel,
  chartGrid,
  chartLegend,
  useChartColors,
  formatGmt7Hm,
  monoTooltip,
  timeDataZoom,
  valueAxis,
} from "../../charts/ucChart";

type Pt = { ts?: string; value?: number | null; net?: number | null };

export function OverviewIntradayChart({
  lang,
  date,
  slot,
  refreshKey,
}: {
  lang: Lang;
  date: string;
  slot: string;
  refreshKey: number;
}) {
  const q = useQuery({
    queryKey: ["market-intraday", date, slot, refreshKey],
    queryFn: () =>
      apiGet<{ vn30?: Pt[]; foreign_net?: Pt[] }>(
        `/market/${date}/intraday?at=${encodeURIComponent(slot)}`,
      ),
  });
  const colors = useChartColors();
  const vn30 = q.data?.body.data?.vn30 || [];
  const foreign = q.data?.body.data?.foreign_net || [];
  const option = useMemo(() => {
    const vnSeries = vn30
      .map((p) => {
        const ms = p.ts ? Date.parse(String(p.ts)) : NaN;
        return Number.isFinite(ms) && p.value != null ? ([ms, Number(p.value)] as [number, number]) : null;
      })
      .filter(Boolean) as [number, number][];
    const fSeries = foreign
      .map((p) => {
        const ms = p.ts ? Date.parse(String(p.ts)) : NaN;
        return Number.isFinite(ms) ? ([ms, Number(p.net ?? 0)] as [number, number]) : null;
      })
      .filter(Boolean) as [number, number][];
    return {
      backgroundColor: "transparent",
      animation: false,
      grid: chartGrid(),
      tooltip: monoTooltip(colors, lang, {
        [t(lang, "overview.vn30")]: "index",
        [t(lang, "overview.foreignNet")]: "vnd",
      }),
      dataZoom: timeDataZoom(),
      legend: chartLegend(colors, [t(lang, "overview.vn30"), t(lang, "overview.foreignNet")]),
      xAxis: {
        type: "time" as const,
        axisLabel: {
          ...categoryAxisLabel(colors),
          formatter: (v: number) => formatGmt7Hm(v),
        },
      },
      yAxis: [
        valueAxis(colors, lang, "index", {
          scale: true,
          splitLine: { lineStyle: { color: colors.grid } },
        }),
        valueAxis(colors, lang, "vnd", {
          scale: true,
          splitLine: { show: false },
        }),
      ],
      series: [
        {
          name: t(lang, "overview.vn30"),
          type: "line" as const,
          showSymbol: false,
          yAxisIndex: 0,
          data: vnSeries,
          lineStyle: { width: 1.5, color: colors.accent },
          itemStyle: { color: colors.accent },
        },
        {
          name: t(lang, "overview.foreignNet"),
          type: "bar" as const,
          yAxisIndex: 1,
          data: fSeries,
          itemStyle: {
            color: (params: { data?: [number, number] }) =>
              (params.data?.[1] ?? 0) >= 0 ? colors.up : colors.down,
          },
          barMaxWidth: 3,
        },
      ],
    };
  }, [vn30, foreign, colors, lang]);

  return (
    <ChartFrame
      lang={lang}
      title={t(lang, "overview.intraday")}
      option={option}
      fill
      loading={q.isLoading}
      group="overview-module"
      exportName={`overview-intraday-${date}`}
    />
  );
}
