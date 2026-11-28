import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { axisSpan } from "../../charts/axisRange";
import { apiGet } from "../../api/client";
import { ChartFrame } from "../../components/ChartFrame";
import { t } from "../../i18n";
import type { Lang } from "../../state/prefs";
import {
  categoryAxisLabel,
  chartGrid,
  chartLegend,
  useChartColors,
  markLineLabelStyle,
  monoTooltip,
  valueAxis,
} from "../../charts/ucChart";

type Point = {
  notional_vnd?: string;
  impact_bps_lo?: number;
  impact_bps_hi?: number;
  minutes?: number | null;
};

type Curve = {
  points?: Point[];
  warn_notional_vnd?: string;
  reject_notional_vnd?: string;
};

export function PretradeCostCurve({
  lang,
  symbol,
  side,
  asOf,
  rho,
  currentNotional,
}: {
  lang: Lang;
  symbol: string;
  side: string;
  asOf: string;
  rho: string;
  currentNotional?: string | null;
}) {
  const colors = useChartColors();
  const q = useQuery({
    queryKey: ["pretrade-cost-curve", symbol, side, asOf, rho],
    queryFn: () =>
      apiGet<Curve>(
        `/pretrade/cost-curve?symbol=${encodeURIComponent(symbol)}&side=${encodeURIComponent(side)}&as_of=${encodeURIComponent(asOf)}&rho=${encodeURIComponent(rho)}`,
      ),
    enabled: !!symbol && !!asOf,
  });
  const d = q.data?.body.data;
  const option = useMemo(() => {
    const pts = d?.points || [];
    const xs = pts.map((p) => Number(p.notional_vnd || 0) / 1e9);
    const lo = pts.map((p) => p.impact_bps_lo ?? null);
    const hi = pts.map((p) => p.impact_bps_hi ?? null);
    const mins = pts.map((p) => p.minutes ?? null);
    const warn = Number(d?.warn_notional_vnd || 0) / 1e9;
    const reject = Number(d?.reject_notional_vnd || 0) / 1e9;
    const cur = currentNotional ? Number(currentNotional) / 1e9 : null;
    // Log axis: keep the usual 1–50bn window, widened for any point or limit outside it.
    const [xMin, xMax] = axisSpan(
      [...xs, warn, reject, cur].filter((v) => v != null && v > 0),
      [1, 50],
    );
    const notionalUnit = lang === "en" ? "bn VND" : "tỷ VND";
    const loName = t(lang, "pretrade.impactLo");
    const hiName = t(lang, "pretrade.impactHi");
    const minName = t(lang, "pretrade.estMinutes");
    const curName = `${t(lang, "pretrade.currentOrder")} (${notionalUnit})`;
    const warnFmt =
      warn > 0
        ? t(lang, "pretrade.warnMarkLine").replace("{n}", String(Math.round(warn * 10) / 10))
        : "";
    const rejectFmt =
      reject > 0
        ? t(lang, "pretrade.rejectMarkLine").replace("{n}", String(Math.round(reject * 10) / 10))
        : "";
    const markLineData = [
      warn > 0
        ? {
            xAxis: warn,
            name: warnFmt,
            lineStyle: { color: colors.warn },
            label: {
              ...markLineLabelStyle(colors),
              position: "insideEndTop" as const,
              align: "center" as const,
              rotate: 0,
              formatter: warnFmt,
            },
          }
        : null,
      reject > 0
        ? {
            xAxis: reject,
            name: rejectFmt,
            lineStyle: { color: colors.down },
            label: {
              ...markLineLabelStyle(colors),
              position: "insideEndTop" as const,
              align: "center" as const,
              rotate: 0,
              formatter: rejectFmt,
            },
          }
        : null,
    ].filter(Boolean);
    const series: object[] = [
      {
        name: loName,
        type: "line",
        data: xs.map((x, i) => [x, lo[i]]),
        showSymbol: false,
        lineStyle: { width: 1, color: colors.accent },
        areaStyle: { opacity: 0 },
        markLine: { symbol: "none", data: markLineData },
      },
      {
        name: hiName,
        type: "line",
        data: xs.map((x, i) => [x, hi[i]]),
        showSymbol: false,
        lineStyle: { width: 1, color: colors.accent },
        areaStyle: { color: colors.accent, opacity: 0.12 },
      },
      {
        name: minName,
        type: "line",
        yAxisIndex: 1,
        data: xs.map((x, i) => [x, mins[i]]),
        showSymbol: false,
        lineStyle: { width: 1, type: "dashed", color: colors.muted },
      },
    ];
    if (cur != null && Number.isFinite(cur)) {
      let y = hi[0] ?? 0;
      for (let i = 0; i < xs.length - 1; i++) {
        if (cur >= xs[i]! && cur <= xs[i + 1]!) {
          const t0 = (cur - xs[i]!) / (xs[i + 1]! - xs[i]! || 1);
          y = (hi[i] ?? 0) * (1 - t0) + (hi[i + 1] ?? 0) * t0;
          break;
        }
      }
      series.push({
        name: curName,
        type: "scatter",
        data: [[cur, y]],
        symbolSize: 12,
        itemStyle: { color: colors.up },
        z: 10,
      });
    }
    return {
      backgroundColor: "transparent",
      animation: false,
      grid: chartGrid({ right: 64 }),
      tooltip: monoTooltip(colors),
      legend: chartLegend(colors, [loName, hiName, minName, curName]),
      xAxis: {
        type: "log" as const,
        name: lang === "en" ? "bn VND" : "tỷ VND",
        nameLocation: "middle" as const,
        nameGap: 28,
        nameTextStyle: { color: colors.muted, fontSize: 10 },
        axisLabel: categoryAxisLabel(colors),
        min: xMin,
        max: xMax,
      },
      yAxis: [
        valueAxis(colors, lang, "bps", {
          name: "bps",
          nameLocation: "middle",
          nameGap: 40,
          nameTextStyle: { color: colors.muted, fontSize: 10 },
          splitLine: { lineStyle: { color: colors.grid } },
        }),
        valueAxis(colors, lang, "count", {
          name: t(lang, "pretrade.axisMinutes"),
          nameLocation: "middle",
          nameGap: 36,
          nameTextStyle: { color: colors.muted, fontSize: 10 },
          splitLine: { show: false },
        }),
      ],
      series,
    };
  }, [d, colors, lang, currentNotional]);

  return (
    <ChartFrame
      lang={lang}
      title={t(lang, "pretrade.costCurve")}
      option={option}
      fill
      loading={q.isLoading}
      exportName={`pretrade-cost-${symbol}`}
    />
  );
}
