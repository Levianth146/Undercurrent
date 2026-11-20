import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import ReactECharts from "echarts-for-react";
import { apiGet } from "../../api/client";
import { PanelTitleStrip } from "../../components/PanelTitleStrip";
import { DisclaimerFooter } from "../../components/DisclaimerFooter";
import { PanelState } from "../../components/PanelState";
import { t } from "../../i18n";
import { classLabel } from "../../i18n/labels";
import type { Lang } from "../../state/prefs";
import { FIXED_SLOTS, isValidSlot, snapSlot } from "../../state/slot";
import { formatClock } from "../../format/time";
import { ForeignRankingGrid, type ForeignRankRow } from "./ForeignRankingGrid";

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
      apiGet<{ ranking?: ForeignRankRow[]; rows?: ForeignRankRow[] }>(
        `/foreign/${date}?at=${encodeURIComponent(slot)}`,
      ),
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

  const points = series.data?.body.data?.items || [];
  const selected = rows.find((r) => r.symbol === symbol);
  const alerts = (selected?.open_alerts || []) as {
    alert_type?: string;
    severity?: string;
    ts?: string;
  }[];

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%" }}>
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
      <div style={{ padding: 4, display: "flex", gap: 8 }}>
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
      <div style={{ display: "flex", flex: 1, minHeight: 0 }}>
        <div style={{ flex: 1, minWidth: 0 }}>
          <ForeignRankingGrid lang={lang} rows={rows} onSelect={setSymbol} />
        </div>
        {symbol ? (
          <div
            style={{
              width: 360,
              borderLeft: "1px solid var(--grid)",
              display: "flex",
              flexDirection: "column",
            }}
          >
            <div style={{ padding: "4px 8px", fontWeight: 600 }}>
              {symbol}{" "}
              <span title={selected?.class || undefined} style={{ color: "var(--muted)" }}>
                {classLabel(lang, selected?.class)}
              </span>
            </div>
            <div style={{ padding: "0 8px", color: "var(--muted)", fontSize: 11 }}>
              {t(lang, "foreign.chart")}
            </div>
            <ReactECharts
              style={{ height: 200 }}
              option={{
                backgroundColor: "transparent",
                grid: { left: 40, right: 16, top: 16, bottom: 28 },
                tooltip: { trigger: "axis" },
                xAxis: {
                  type: "category",
                  data: points.map((p) => formatClock(p.ts)),
                  axisLabel: { color: "var(--muted)", fontSize: 10 },
                },
                yAxis: [
                  {
                    type: "value",
                    axisLabel: { color: "var(--muted)", fontSize: 10 },
                    splitLine: { lineStyle: { color: "var(--grid)", width: 1 } },
                  },
                ],
                series: [
                  {
                    name: "net",
                    type: "bar",
                    data: points.map((p) => p.foreign_net ?? 0),
                    itemStyle: { color: "var(--accent)" },
                    barWidth: 4,
                  },
                  {
                    name: "S+",
                    type: "line",
                    showSymbol: false,
                    data: points.map((p) => p.s_pos ?? null),
                    lineStyle: { width: 1, color: "var(--up)" },
                  },
                  {
                    name: "S−",
                    type: "line",
                    showSymbol: false,
                    data: points.map((p) => p.s_neg ?? null),
                    lineStyle: { width: 1, color: "var(--down)" },
                  },
                  {
                    name: "alert",
                    type: "scatter",
                    data: points
                      .map((p, i) => (p.alert ? [i, p.foreign_net ?? 0] : null))
                      .filter(Boolean),
                    symbol: "triangle",
                    symbolSize: 8,
                    itemStyle: { color: "var(--warn)" },
                  },
                ],
              }}
            />
            <div style={{ padding: 8, borderTop: "1px solid var(--grid)", flex: 1, overflow: "auto" }}>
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
      <DisclaimerFooter lang={lang} />
    </div>
  );
}
