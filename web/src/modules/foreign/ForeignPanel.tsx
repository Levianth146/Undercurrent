import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { connect } from "echarts";
import { apiGet } from "../../api/client";
import { PanelTitleStrip } from "../../components/PanelTitleStrip";
import { SymbolCombobox } from "../../components/SymbolCombobox";
import { PanelState } from "../../components/PanelState";
import { QuickRead } from "../../components/QuickRead";
import { ChartFrame } from "../../components/ChartFrame";
import { t } from "../../i18n";
import { classLabel, severityLabel } from "../../i18n/labels";
import type { Lang } from "../../state/prefs";
import { isValidSlot } from "../../state/slot";
import { formatClock } from "../../format/time";
import { ForeignRankingGrid, type ForeignRankRow } from "./ForeignRankingGrid";
import type { QuickReadStat } from "../../components/QuickRead";
import {
  mapForeignSeriesPoints,
  sessionTimeBounds,
  type ForeignSeriesPt,
} from "./foreignSeries";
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

// Link cursors for charts in this module
connect("foreign-module");

export function ForeignPanel({
  lang,
  date,
  slot,
  onSlot: _onSlot,
  refreshKey,
  focusSymbol,
}: {
  lang: Lang;
  date: string;
  slot: string;
  onSlot: (s: string) => void;
  refreshKey: number;
  focusSymbol?: string;
}) {
  void _onSlot;
  const [symbol, setSymbol] = useState<string | null>(null);
  useEffect(() => {
    if (focusSymbol) setSymbol(focusSymbol.toUpperCase());
  }, [focusSymbol]);
  const ranking = useQuery({
    queryKey: ["foreign", date, slot, refreshKey],
    queryFn: () =>
      apiGet<{
        ranking?: ForeignRankRow[];
        rows?: ForeignRankRow[];
        quick_read?: { vi?: string; en?: string };
      }>(`/foreign/${date}?at=${encodeURIComponent(slot)}`),
    enabled: isValidSlot(slot),
  });
  const series = useQuery({
    queryKey: ["foreign-series", date, symbol, refreshKey],
    queryFn: () =>
      apiGet<{ points?: ForeignSeriesPt[] }>(
        `/foreign/${date}/${encodeURIComponent(symbol!)}?limit=500`,
      ),
    enabled: !!symbol,
  });

  const data = ranking.data?.body.data;
  const rows: ForeignRankRow[] =
    data?.ranking ||
    data?.rows ||
    (Array.isArray(data) ? (data as ForeignRankRow[]) : []);

  // Prefer SSI (fixture stock) then first ranking row so the detail chart mounts
  useEffect(() => {
    if (symbol || !rows.length) return;
    const ssi = rows.find((r) => String(r.symbol || "").toUpperCase() === "SSI");
    setSymbol(String((ssi || rows[0]).symbol || ""));
  }, [rows, symbol]);

  const seriesRaw = series.data?.body.data;
  const points: ForeignSeriesPt[] = Array.isArray(seriesRaw)
    ? (seriesRaw as ForeignSeriesPt[])
    : ((seriesRaw as { points?: ForeignSeriesPt[] } | undefined)?.points ?? []);
  const selected = rows.find((r) => r.symbol === symbol);
  const alerts = (selected?.open_alerts || []) as {
    alert_type?: string;
    severity?: string;
    ts?: string;
  }[];
  const colors = useChartColors();
  const chartOption = useMemo(() => {
    const netName = t(lang, "chart.net");
    const alertName = t(lang, "chart.alert");
    const { min: xMin, max: xMax } = sessionTimeBounds(date);
    const { net, sPos, sNeg, alertPts } = mapForeignSeriesPoints(points);
    const zoom = timeDataZoom({ right: 48 }).map((z) => ({ ...z, start: 0, end: 100 }));
    return {
      backgroundColor: "transparent",
      animation: false,
      grid: chartGrid({ bottom: 56, right: 48 }),
      tooltip: {
        ...monoTooltip(colors, lang, {
          [netName]: "vnd",
          "S+": "ratio",
          "S−": "ratio",
          [alertName]: "count",
        }),
        confine: true,
      },
      axisPointer: { link: [{ xAxisIndex: "all" as const }] },
      dataZoom: zoom,
      legend: chartLegend(colors, [netName, "S+", "S−", alertName]),
      xAxis: {
        type: "time" as const,
        min: xMin,
        max: xMax,
        axisLabel: {
          ...categoryAxisLabel(colors),
          formatter: (v: number) => formatGmt7Hm(v),
        },
      },
      yAxis: [
        valueAxis(colors, lang, "vnd", {
          scale: true,
          splitLine: { lineStyle: { color: colors.grid, width: 1 } },
        }),
        valueAxis(colors, lang, "ratio", {
          scale: true,
          splitLine: { show: false },
        }),
      ],
      series: [
        {
          name: netName,
          type: "bar" as const,
          yAxisIndex: 0,
          data: net,
          itemStyle: { color: colors.accent },
          barMaxWidth: 4,
        },
        {
          name: "S+",
          type: "line" as const,
          yAxisIndex: 1,
          showSymbol: false,
          data: sPos,
          lineStyle: { width: 1.5, color: colors.up },
        },
        {
          name: "S−",
          type: "line" as const,
          yAxisIndex: 1,
          showSymbol: false,
          data: sNeg,
          lineStyle: { width: 1.5, color: colors.down },
        },
        {
          name: alertName,
          type: "scatter" as const,
          yAxisIndex: 0,
          data: alertPts,
          symbol: "triangle",
          symbolSize: 8,
          itemStyle: { color: colors.warn },
        },
      ],
    };
  }, [points, colors, lang, date]);

  return (
    <div className="uc-panel-stack" data-testid="foreign-panel">
      <PanelTitleStrip
        lang={lang}
        title={t(lang, "nav.foreign")}
        descKey="panel.desc.foreign"
        dateSlot={`${date} ${slot}`}
        quality={ranking.data?.body.quality}
        runId={ranking.data?.body.run_id}
        configHash={ranking.data?.body.engine_config_hash}
        stageHint={ranking.data?.body.stage_hint}
        dqFlags={ranking.data?.body.dq_flags}
        pending={ranking.isLoading}
      />
      <QuickRead
        lang={lang}
        payload={data?.quick_read}
        stats={(() => {
          const byBuy = [...rows]
            .filter((r) => Number(r.s_pos ?? 0) > 0)
            .sort((a, b) => Number(b.s_pos ?? 0) - Number(a.s_pos ?? 0))
            .slice(0, 3);
          const bySell = [...rows]
            .filter((r) => Number(r.s_neg ?? 0) > 0)
            .sort((a, b) => Number(b.s_neg ?? 0) - Number(a.s_neg ?? 0))
            .slice(0, 3);
          const maxBuy = Math.max(1, ...byBuy.map((r) => Number(r.s_pos) || 0));
          const maxSell = Math.max(1, ...bySell.map((r) => Number(r.s_neg) || 0));
          const fmtS = (v: number | null | undefined) =>
            v == null || Number.isNaN(Number(v))
              ? "—"
              : Number(v).toLocaleString(lang === "en" ? "en-US" : "vi-VN", {
                  maximumFractionDigits: 1,
                });
          const stats: QuickReadStat[] = [];
          byBuy.forEach((r) => {
            stats.push({
              group: t(lang, "foreign.topBuy"),
              label: "",
              value: `${r.symbol} ${fmtS(r.s_pos)}`,
              bar: Number(r.s_pos) || 0,
              barMax: maxBuy,
              tone: "up",
            });
          });
          bySell.forEach((r) => {
            stats.push({
              group: t(lang, "foreign.topSell"),
              label: "",
              value: `${r.symbol} ${fmtS(r.s_neg)}`,
              bar: Number(r.s_neg) || 0,
              barMax: maxSell,
              tone: "down",
            });
          });
          return stats;
        })()}
      />
      {!isValidSlot(slot) ? <PanelState lang={lang} kind="error" detail="slot" /> : null}
      {ranking.isLoading ? <PanelState lang={lang} kind="loading" /> : null}
      <div
        className="uc-panel-grow"
        data-uc-section="foreign-ranking"
        style={{ flex: "1 1 40%", minHeight: 160, width: "100%" }}
      >
        <ForeignRankingGrid
          lang={lang}
          rows={rows}
          loading={ranking.isLoading}
          onSelect={setSymbol}
        />
      </div>
      {symbol ? (
        <div
          data-uc-section="foreign-detail"
          style={{
            display: "flex",
            flexDirection: "column",
            flex: "1 1 260px",
            minHeight: 260,
            width: "100%",
            gap: 0,
          }}
        >
          <div className="uc-symbol-row">
            <label className="uc-symbol-pick">
              {t(lang, "pretrade.symbol")}
              <SymbolCombobox
                lang={lang}
                value={symbol}
                onChange={setSymbol}
                testId="foreign-symbol"
                width={80}
              />
            </label>
          </div>
          <div
            className="uc-chart-host"
            style={{ flex: "1 1 220px", minHeight: 220, width: "100%" }}
            data-testid="foreign-detail-chart"
          >
            <ChartFrame
              lang={lang}
              title={
                selected?.class
                  ? `${symbol} · ${classLabel(lang, selected.class)}`
                  : `${symbol} · ${t(lang, "foreign.chart")}`
              }
              option={chartOption}
              loading={series.isLoading}
              fill
              group="foreign-module"
              exportName={`foreign-${symbol}-${date}`}
            />
          </div>
          <div
            style={{
              flex: "0 0 auto",
              borderTop: "1px solid var(--grid)",
              padding: 8,
              width: "100%",
            }}
            data-testid="foreign-alerts"
          >
            <strong>{t(lang, "foreign.alerts")}</strong>
            {ranking.isLoading ? (
              <div style={{ color: "var(--muted)" }}>{t(lang, "state.loading")}</div>
            ) : alerts.length === 0 ? (
              <div style={{ color: "var(--muted)" }}>{t(lang, "overview.alertsEmpty")}</div>
            ) : (
              <ul style={{ margin: "4px 0", paddingLeft: 16 }}>
                {alerts.map((a, i) => (
                  <li key={i} style={{ fontFamily: "var(--font-num)" }}>
                    {formatClock(a.ts)} ·{" "}
                    <span title={a.alert_type}>{classLabel(lang, a.alert_type)}</span> ·{" "}
                    {severityLabel(lang, a.severity, "alert")}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      ) : null}
    </div>
  );
}
