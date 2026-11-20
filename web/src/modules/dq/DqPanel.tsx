import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AgGridReact } from "ag-grid-react";
import type { ColDef } from "ag-grid-community";
import { apiGet } from "../../api/client";
import { PanelTitleStrip } from "../../components/PanelTitleStrip";
import { PanelState } from "../../components/PanelState";
import { ChartFrame } from "../../components/ChartFrame";
import { t } from "../../i18n";
import { gridLocaleText } from "../../i18n/labels";
import type { Lang } from "../../state/prefs";
import { formatClock } from "../../format/time";
import { cssChartColors, monoTooltip, timeDataZoom } from "../../charts/ucChart";
import { buildGridTheme, gridDefaultColDef } from "../../theme/agGridTheme";
import { dqIssueSentence, isTechnicalIssue } from "./dqCatalog";

type Issue = { issue_type?: string; severity?: string; count?: number; n?: number };

type SymRow = {
  symbol?: string;
  frames?: number;
  stale_regress?: number;
  first_foreign_ts?: string | null;
};

type DqData = {
  coverage?: { frames_seen?: number; frames?: number };
  latency?: {
    p50_ms?: number | null;
    p95_ms?: number | null;
    p99_ms?: number | null;
    p50?: number | null;
    p95?: number | null;
    p99?: number | null;
  };
  feed_reliability?: {
    disconnects_during_cont?: number;
    disconnects?: unknown;
    token_renewals?: unknown;
  };
  token_renewals?: number;
  issues?: Issue[];
  quality?: string;
  latency_histogram?: { lo_ms?: number; hi_ms?: number; n?: number }[];
  frames_per_minute?: { ts?: string; n?: number }[];
  per_symbol?: SymRow[];
};

export function DqPanel({
  lang,
  date,
  refreshKey,
}: {
  lang: Lang;
  date: string;
  refreshKey: number;
}) {
  const [techOpen, setTechOpen] = useState(false);
  const theme = useMemo(() => buildGridTheme("quartz"), []);
  const q = useQuery({
    queryKey: ["dq-full", date, refreshKey],
    queryFn: () => apiGet<DqData>(`/dq/${date}`),
  });
  const trend = useQuery({
    queryKey: ["dq-trend", refreshKey],
    queryFn: () =>
      apiGet<{ points?: { session_date?: string; p50_ms?: number; p95_ms?: number; frames?: number; disconnects?: number }[] }>(
        "/dq/trend",
      ),
  });
  const d = q.data?.body.data;
  const colors = useMemo(() => cssChartColors(), []);
  const issues = d?.issues || [];
  const main = issues.filter((i) => !isTechnicalIssue(i.issue_type));
  const tech = issues.filter((i) => isTechnicalIssue(i.issue_type));
  const symCols = useMemo<ColDef<SymRow>[]>(
    () => [
      { field: "symbol", headerName: t(lang, "col.symbol"), width: 80, pinned: "left" },
      {
        field: "frames",
        headerName: t(lang, "dq.frames"),
        width: 90,
        type: "rightAligned",
        cellClass: "uc-num",
      },
      {
        field: "stale_regress",
        headerName: t(lang, "dq.staleRegress"),
        width: 120,
        type: "rightAligned",
        cellClass: "uc-num",
      },
      {
        field: "first_foreign_ts",
        headerName: t(lang, "dq.firstForeign"),
        flex: 1,
        minWidth: 120,
        valueFormatter: (p) =>
          p.value ? formatClock(String(p.value)) : "—",
      },
    ],
    [lang],
  );
  const trendOpt = useMemo(() => {
    const pts = trend.data?.body.data?.points || [];
    const xs = pts.map((p) => p.session_date || "");
    return {
      backgroundColor: "transparent",
      animation: false,
      grid: { left: 44, right: 44, top: 28, bottom: 36 },
      tooltip: monoTooltip(colors),
      legend: {
        data: ["p50", "p95", t(lang, "dq.frames"), t(lang, "dq.disconnects")],
        textStyle: { color: colors.text, fontSize: 10 },
      },
      xAxis: { type: "category" as const, data: xs, axisLabel: { color: colors.muted, fontSize: 10 } },
      yAxis: [
        {
          type: "value" as const,
          name: "ms",
          axisLabel: { color: colors.muted, fontSize: 10 },
          splitLine: { lineStyle: { color: colors.grid } },
        },
        {
          type: "value" as const,
          axisLabel: { color: colors.muted, fontSize: 10 },
          splitLine: { show: false },
        },
      ],
      series: [
        { name: "p50", type: "line" as const, data: pts.map((p) => p.p50_ms ?? null), showSymbol: false },
        { name: "p95", type: "line" as const, data: pts.map((p) => p.p95_ms ?? null), showSymbol: false },
        {
          name: t(lang, "dq.frames"),
          type: "bar" as const,
          yAxisIndex: 1,
          data: pts.map((p) => p.frames ?? null),
          barMaxWidth: 10,
          itemStyle: { color: colors.accent, opacity: 0.35 },
        },
        {
          name: t(lang, "dq.disconnects"),
          type: "line" as const,
          yAxisIndex: 1,
          data: pts.map((p) => p.disconnects ?? null),
          showSymbol: true,
          symbolSize: 6,
          lineStyle: { type: "dashed" as const, color: colors.warn },
        },
      ],
    };
  }, [trend.data, colors, lang]);


  const histOpt = useMemo(() => {
    const rows = d?.latency_histogram || [];
    return {
      backgroundColor: "transparent",
      animation: false,
      grid: { left: 44, right: 12, top: 16, bottom: 36 },
      tooltip: monoTooltip(colors),
      xAxis: {
        type: "category" as const,
        data: rows.map((r) => `${r.lo_ms ?? 0}`),
        name: "ms",
        axisLabel: { color: colors.muted, fontSize: 10 },
      },
      yAxis: {
        type: "value" as const,
        axisLabel: { color: colors.muted, fontSize: 10 },
        splitLine: { lineStyle: { color: colors.grid } },
      },
      series: [
        {
          type: "bar" as const,
          data: rows.map((r) => r.n ?? 0),
          itemStyle: { color: colors.accent },
          barMaxWidth: 14,
        },
      ],
    };
  }, [d?.latency_histogram, colors]);

  const fpmOpt = useMemo(() => {
    const rows = d?.frames_per_minute || [];
    // Sparse bars only — no connecting line across pre-open / lunch gaps
    const series = rows
      .map((r) => {
        const ms = r.ts ? Date.parse(String(r.ts)) : NaN;
        return Number.isFinite(ms) ? ([ms, r.n ?? 0] as [number, number]) : null;
      })
      .filter(Boolean) as [number, number][];
    return {
      backgroundColor: "transparent",
      animation: false,
      grid: { left: 52, right: 12, top: 16, bottom: 48, containLabel: false },
      tooltip: monoTooltip(colors),
      dataZoom: timeDataZoom(),
      xAxis: { type: "time" as const, axisLabel: { color: colors.muted, fontSize: 10 } },
      yAxis: {
        type: "value" as const,
        axisLabel: { color: colors.muted, fontSize: 10, margin: 8 },
        splitLine: { lineStyle: { color: colors.grid } },
      },
      series: [
        {
          type: "bar" as const,
          data: series,
          itemStyle: { color: colors.accent },
          barMaxWidth: 3,
          large: true,
        },
      ],
    };
  }, [d?.frames_per_minute, colors]);

  return (
    <div className="uc-panel-stack" data-testid="dq-panel">
      <PanelTitleStrip
        lang={lang}
        title={t(lang, "nav.dq")}
        descKey="panel.desc.dq"
        dateSlot={date}
        quality={q.data?.body.quality || d?.quality}
      />
      {q.isLoading ? <PanelState lang={lang} kind="loading" /> : null}
      <div style={{ padding: "0 10px", flex: "0 0 auto", maxHeight: 120, overflow: "auto" }}>
        <ul style={{ margin: 0, paddingLeft: 18, fontFamily: "var(--font-ui)" }}>
          {main.map((i) => {
            const n = i.count ?? i.n ?? 0;
            const code = i.issue_type || "—";
            return (
              <li key={code} title={code} style={{ marginBottom: 4 }}>
                {dqIssueSentence(lang, code, n)}
              </li>
            );
          })}
          {main.length === 0 ? (
            <li style={{ color: "var(--muted)" }}>{t(lang, "state.noData")}</li>
          ) : null}
        </ul>
        {tech.length ? (
          <div>
            <button
              type="button"
              data-testid="dq-tech-toggle"
              onClick={() => setTechOpen((v) => !v)}
              style={{
                border: "1px solid var(--grid)",
                background: "var(--bg)",
                height: 22,
                padding: "0 8px",
                cursor: "pointer",
                fontFamily: "var(--font-ui)",
                fontSize: 11,
              }}
            >
              {t(lang, "dq.technical")} ({tech.length})
            </button>
            {techOpen ? (
              <ul style={{ margin: "6px 0 0", paddingLeft: 18, color: "var(--muted)" }}>
                {tech.map((i) => {
                  const n = i.count ?? i.n ?? 0;
                  const code = i.issue_type || "—";
                  return (
                    <li key={code} title={code}>
                      {dqIssueSentence(lang, code, n)}
                    </li>
                  );
                })}
              </ul>
            ) : null}
          </div>
        ) : null}
      </div>
      <div
        className="uc-panel-grow"
        style={{ display: "flex", gap: 8, flex: "1 1 220px", minHeight: 200 }}
      >
        <div className="uc-chart-host" style={{ minHeight: 200, overflow: "hidden" }}>
          <ChartFrame
            lang={lang}
            title={t(lang, "dq.latencyHist")}
            option={histOpt}
            fill
            exportName={`dq-latency-${date}`}
          />
        </div>
        <div
          className="uc-chart-host"
          data-testid="dq-frames-per-min"
          style={{ minHeight: 200, overflow: "hidden" }}
        >
          <ChartFrame
            lang={lang}
            title={t(lang, "dq.framesPerMin")}
            option={fpmOpt}
            fill
            exportName={`dq-fpm-${date}`}
          />
        </div>
      </div>
      <div className="uc-chart-host" style={{ flex: "1 1 200px", minHeight: 0 }}>
        <ChartFrame
          lang={lang}
          title={t(lang, "dq.trend")}
          option={trendOpt}
          fill
          exportName="dq-trend"
        />
      </div>
      <strong style={{ padding: "0 10px", fontFamily: "var(--font-ui)" }}>
        {t(lang, "dq.perSymbol")}
      </strong>
      <div
        className="ag-theme-uc"
        style={{
          flex: "0 0 auto",
          height: Math.min(24 + 22 * Math.max((d?.per_symbol || []).length, 1) + 4, 140),
        }}
      >
        <AgGridReact<SymRow>
          theme={theme}
          rowData={d?.per_symbol || []}
          columnDefs={symCols}
          defaultColDef={gridDefaultColDef}
          localeText={gridLocaleText(lang)}
          headerHeight={24}
          rowHeight={22}
        />
      </div>
    </div>
  );
}
