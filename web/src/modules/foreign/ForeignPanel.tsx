import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { connect } from "echarts";
import { apiGet } from "../../api/client";
import { PanelTitleStrip } from "../../components/PanelTitleStrip";
import { PanelState } from "../../components/PanelState";
import { QuickRead } from "../../components/QuickRead";
import { ChartFrame } from "../../components/ChartFrame";
import { t } from "../../i18n";
import { classLabel } from "../../i18n/labels";
import type { Lang } from "../../state/prefs";
import { FIXED_SLOTS, isValidSlot, snapSlot } from "../../state/slot";
import { formatClock } from "../../format/time";
import { ForeignRankingGrid, type ForeignRankRow } from "./ForeignRankingGrid";
import {
  categoryAxisLabel,
  chartGrid,
  chartLegend,
  cssChartColors,
  monoTooltip,
  timeDataZoom,
  valueAxisLabel,
} from "../../charts/ucChart";

// Link cursors for charts in this module
connect("foreign-module");

export function ForeignPanel({
  lang,
  date,
  slot,
  onSlot,
  refreshKey,
}: {
  lang: Lang;
  date: string;
  slot: string;
  onSlot: (s: string) => void;
  refreshKey: number;
}) {
  const [symbol, setSymbol] = useState<string | null>(null);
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
      apiGet<{
        items?: {
          ts?: string;
          foreign_net?: number;
          s_pos?: number;
          s_neg?: number;
          alert?: boolean;
        }[];
      }>(`/foreign/${date}/${symbol}`),
    enabled: !!symbol,
  });

  const data = ranking.data?.body.data;
  const rows: ForeignRankRow[] =
    data?.ranking ||
    data?.rows ||
    (Array.isArray(data) ? (data as ForeignRankRow[]) : []);

  type SeriesPt = {
    ts?: string;
    foreign_net?: number;
    s_pos?: number;
    s_neg?: number;
    alert?: boolean;
  };
  const seriesRaw = series.data?.body.data;
  const points: SeriesPt[] = Array.isArray(seriesRaw)
    ? (seriesRaw as SeriesPt[])
    : ((seriesRaw as { items?: SeriesPt[] } | undefined)?.items ?? []);
  const selected = rows.find((r) => r.symbol === symbol);
  const alerts = (selected?.open_alerts || []) as {
    alert_type?: string;
    severity?: string;
    ts?: string;
  }[];
  const colors = useMemo(() => cssChartColors(), []);
  const chartOption = useMemo(
    () => ({
      backgroundColor: "transparent",
      animation: false,
      grid: chartGrid({ bottom: 48 }),
      tooltip: monoTooltip(colors),
      axisPointer: { link: [{ xAxisIndex: "all" as const }] },
      dataZoom: timeDataZoom(),
      legend: chartLegend(colors, ["net", "S+", "S−", "alert"]),
      xAxis: {
        type: "time" as const,
        data: undefined,
        axisLabel: categoryAxisLabel(colors),
      },
      yAxis: {
        type: "value" as const,
        splitNumber: 5,
        axisLabel: valueAxisLabel(colors, lang),
        splitLine: { lineStyle: { color: colors.grid, width: 1 } },
      },
      series: [
        {
          name: "net",
          type: "bar" as const,
          data: points.map((p) => {
            const ms = p.ts ? Date.parse(p.ts) : NaN;
            return Number.isFinite(ms) ? [ms, p.foreign_net ?? 0] : null;
          }),
          itemStyle: { color: colors.accent },
          barMaxWidth: 4,
        },
        {
          name: "S+",
          type: "line" as const,
          showSymbol: false,
          data: points.map((p) => {
            const ms = p.ts ? Date.parse(p.ts) : NaN;
            return Number.isFinite(ms) ? [ms, p.s_pos ?? null] : null;
          }),
          lineStyle: { width: 1, color: colors.up },
        },
        {
          name: "S−",
          type: "line" as const,
          showSymbol: false,
          data: points.map((p) => {
            const ms = p.ts ? Date.parse(p.ts) : NaN;
            return Number.isFinite(ms) ? [ms, p.s_neg ?? null] : null;
          }),
          lineStyle: { width: 1, color: colors.down },
        },
        {
          name: "alert",
          type: "scatter" as const,
          data: points
            .map((p) => {
              if (!p.alert || !p.ts) return null;
              const ms = Date.parse(p.ts);
              return Number.isFinite(ms) ? [ms, p.foreign_net ?? 0] : null;
            })
            .filter(Boolean),
          symbol: "triangle",
          symbolSize: 8,
          itemStyle: { color: colors.warn },
        },
      ],
    }),
    [points, colors, lang],
  );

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
      />
      <QuickRead lang={lang} payload={data?.quick_read} />
      <div style={{ padding: "0 10px", display: "flex", gap: 8 }}>
        <label>
          {t(lang, "foreign.slot")}{" "}
          <select
            value={snapSlot(slot)}
            onChange={(e) => onSlot(snapSlot(e.target.value))}
            style={{ width: 72, fontFamily: "var(--font-mono)" }}
            data-testid="foreign-slot"
          >
            {FIXED_SLOTS.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </label>
      </div>
      {!isValidSlot(slot) ? <PanelState lang={lang} kind="error" detail="slot" /> : null}
      {ranking.isLoading ? <PanelState lang={lang} kind="loading" /> : null}
      <div style={{ display: "flex", flex: 1, minHeight: 0, gap: 12 }}>
        <div style={{ flex: 1, minWidth: 0 }}>
          <ForeignRankingGrid lang={lang} rows={rows} onSelect={setSymbol} />
        </div>
        {symbol ? (
          <div
            style={{
              width: 380,
              borderLeft: "1px solid var(--grid)",
              display: "flex",
              flexDirection: "column",
              gap: 12,
              minHeight: 0,
              height: "100%",
            }}
          >
            <div style={{ padding: "4px 8px", fontWeight: 600 }}>
              {symbol}{" "}
              <span title={selected?.class || undefined} style={{ color: "var(--muted)" }}>
                {classLabel(lang, selected?.class)}
              </span>
            </div>
            <div className="uc-chart-host" style={{ flex: "1 1 220px", minHeight: 0, minWidth: 0 }}>
              <ChartFrame
                lang={lang}
                title={t(lang, "foreign.chart")}
                option={chartOption}
                fill
                group="foreign-module"
                exportName={`foreign-${symbol}`}
                onClick={(p) => {
                  if (p.seriesType === "scatter") {
                    /* alert marker — stay on symbol panel */
                  }
                }}
              />
            </div>
            <div style={{ padding: 8, borderTop: "1px solid var(--grid)", flex: "0 1 30%", overflow: "auto", minHeight: 0 }}>
              <strong>{t(lang, "foreign.alerts")}</strong>
              {alerts.length === 0 ? (
                <div style={{ color: "var(--muted)" }}>{t(lang, "overview.alertsEmpty")}</div>
              ) : (
                <ul style={{ margin: "4px 0", paddingLeft: 16 }}>
                  {alerts.map((a, i) => (
                    <li key={i} style={{ fontFamily: "var(--font-mono)" }}>
                      {formatClock(a.ts)} ·{" "}
                      <span title={a.alert_type}>{classLabel(lang, a.alert_type)}</span> ·{" "}
                      {a.severity}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}
