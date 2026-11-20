import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiGet } from "../../api/client";
import { ChartFrame } from "../../components/ChartFrame";
import { t } from "../../i18n";
import type { Lang } from "../../state/prefs";
import { cssChartColors, monoTooltip } from "../../charts/ucChart";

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
  const colors = useMemo(() => cssChartColors(), []);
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
    const loName = t(lang, "pretrade.impactLo");
    const hiName = t(lang, "pretrade.impactHi");
    const minName = t(lang, "pretrade.estMinutes");
    const curName = t(lang, "pretrade.currentOrder");
    const markLineData = [
      warn > 0
        ? { xAxis: warn, name: t(lang, "pretrade.warnNotional"), lineStyle: { color: colors.warn } }
        : null,
      reject > 0
        ? {
            xAxis: reject,
            name: t(lang, "pretrade.rejectNotional"),
            lineStyle: { color: colors.down },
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
        markLine: { symbol: "none", data: markLineData, label: { fontSize: 9 } },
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
      // Extra right pad so minutes axis labels are not clipped
      grid: { left: 48, right: 64, top: 36, bottom: 40 },
      tooltip: monoTooltip(colors),
      legend: {
        data: [loName, hiName, minName, curName],
        textStyle: { color: colors.text, fontSize: 10 },
      },
      xAxis: {
        type: "log" as const,
        name: "bn VND",
        axisLabel: { color: colors.muted, fontSize: 10 },
        min: 1,
        max: 50,
      },
      yAxis: [
        {
          type: "value" as const,
          name: t(lang, "pretrade.impactBps"),
          axisLabel: { color: colors.muted, fontSize: 10 },
          splitLine: { lineStyle: { color: colors.grid } },
        },
        {
          type: "value" as const,
          name: minName,
          nameGap: 8,
          axisLabel: {
            color: colors.muted,
            fontSize: 10,
            margin: 10,
          },
          splitLine: { show: false },
        },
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
      exportName={`pretrade-cost-${symbol}`}
    />
  );
}
