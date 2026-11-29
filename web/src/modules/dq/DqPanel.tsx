import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AgGridReact } from "ag-grid-react";
import type { ColDef, ICellRendererParams } from "ag-grid-community";
import { apiGet } from "../../api/client";
import { PanelTitleStrip } from "../../components/PanelTitleStrip";
import { PanelState } from "../../components/PanelState";
import { ChartFrame } from "../../components/ChartFrame";
import { t } from "../../i18n";
import { gridLocaleText } from "../../i18n/labels";
import type { Lang } from "../../state/prefs";
import { formatClock } from "../../format/time";
import {
  categoryAxisLabel,
  chartGrid,
  chartLegend,
  useChartColors,
  monoTooltip,
  timeDataZoom,
  valueAxis,
} from "../../charts/ucChart";
import { buildGridTheme, gridDefaultColDef } from "../../theme/agGridTheme";
import { fitAgGridToViewport } from "../../utils/fitAgGrid";
import { displaySymbol } from "../../format/symbolDisplay";
import { dqIssueSentence, isTechnicalIssue } from "./dqCatalog";
import { latencyBins } from "./latencyBins";
import { whenLoaded } from "../../format/pending";

type Issue = { issue_type?: string; severity?: string; count?: number; n?: number };

type SymRow = {
  symbol?: string;
  frames?: number;
  share_pct?: number;
  stale_regress?: number;
  first_frame_ts?: string | null;
  last_frame_ts?: string | null;
  first_foreign_ts?: string | null;
  median_latency_ms?: number | null;
  fpm?: number[];
};

type DqKpi = {
  frames?: number;
  p50_ms?: number | null;
  p95_ms?: number | null;
  p99_ms?: number | null;
  disconnects?: number;
  feed_gaps?: number;
  token_renewals?: number;
  first_frame_ts?: string | null;
  last_frame_ts?: string | null;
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
    feed_gap_bars?: number;
    total_gap_seconds?: number;
  };
  token_renewals?: number;
  issues?: Issue[];
  quality?: string;
  latency_histogram?: { lo_ms?: number; hi_ms?: number; n?: number }[];
  frames_per_minute?: { ts?: string; n?: number }[];
  per_symbol?: SymRow[];
  kpi?: DqKpi;
};

function SparkCell(p: ICellRendererParams<SymRow, number[]>) {
  const vals = p.value || [];
  if (!vals.length) return <span className="uc-muted">—</span>;
  const max = Math.max(...vals, 1);
  const w = Math.max(vals.length, 1);
  const pts = vals
    .map((v, i) => `${(i / (w - 1 || 1)) * 48},${14 - (v / max) * 12}`)
    .join(" ");
  return (
    <svg width={52} height={16} viewBox="0 0 52 16" aria-hidden>
      <polyline
        fill="none"
        stroke="var(--accent)"
        strokeWidth={1.2}
        points={pts}
      />
    </svg>
  );
}

function fmtMs(v: number | null | undefined, lang: Lang): string {
  // null/undefined → "—" (equities with no exchange clock). Real 0 ms stays "0".
  if (v == null || !Number.isFinite(Number(v))) return "—";
  return Number(v).toLocaleString(lang === "en" ? "en-US" : "vi-VN", {
    maximumFractionDigits: 0,
  });
}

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
      apiGet<{
        points?: {
          session_date?: string;
          p50_ms?: number;
          p95_ms?: number;
          frames?: number;
          disconnects?: number;
        }[];
      }>("/dq/trend"),
  });
  const d = q.data?.body.data;
  const colors = useChartColors();
  const issues = d?.issues || [];
  const main = issues.filter((i) => !isTechnicalIssue(i.issue_type));
  const tech = issues.filter((i) => isTechnicalIssue(i.issue_type));

  const kpi: DqKpi = useMemo(() => {
    if (d?.kpi) return d.kpi;
    const lat = d?.latency || {};
    const feed = d?.feed_reliability || {};
    const disc =
      feed.disconnects_during_cont ??
      (Array.isArray(feed.disconnects) ? feed.disconnects.length : 0);
    return {
      frames: d?.coverage?.frames_seen ?? d?.coverage?.frames ?? 0,
      p50_ms: lat.p50_ms ?? lat.p50 ?? null,
      p95_ms: lat.p95_ms ?? lat.p95 ?? null,
      p99_ms: lat.p99_ms ?? lat.p99 ?? null,
      disconnects: typeof disc === "number" ? disc : 0,
      feed_gaps: feed.feed_gap_bars ?? feed.total_gap_seconds ?? 0,
      token_renewals: d?.token_renewals ?? 0,
      first_frame_ts: null,
      last_frame_ts: null,
    };
  }, [d]);

  const showMedianLag = useMemo(() => {
    const rows = d?.per_symbol || [];
    return rows.some(
      (r) => r.median_latency_ms != null && Number(r.median_latency_ms) > 0,
    );
  }, [d?.per_symbol]);

  const symCols = useMemo<ColDef<SymRow>[]>(
    () => {
      const cols: ColDef<SymRow>[] = [
        {
          field: "symbol",
          headerName: t(lang, "col.symbol"),
          minWidth: 72,
          flex: 1,
          pinned: "left",
          valueFormatter: (p) => displaySymbol(p.value as string),
        },
        {
          field: "frames",
          headerName: t(lang, "dq.frames"),
          minWidth: 88,
          flex: 1,
          type: "rightAligned",
          cellClass: "uc-num",
          valueFormatter: (p) =>
            p.value == null
              ? "—"
              : Number(p.value).toLocaleString(lang === "en" ? "en-US" : "vi-VN"),
        },
        {
          field: "share_pct",
          headerName: t(lang, "dq.sharePct"),
          minWidth: 80,
          flex: 1,
          type: "rightAligned",
          cellClass: "uc-num",
          valueFormatter: (p) =>
            p.value == null
              ? "—"
              : `${Number(p.value).toLocaleString(lang === "en" ? "en-US" : "vi-VN", { maximumFractionDigits: 1 })}%`,
        },
        {
          field: "stale_regress",
          headerName: t(lang, "dq.staleRegress"),
          minWidth: 110,
          flex: 1,
          type: "rightAligned",
          cellClass: "uc-num",
        },
        {
          field: "first_frame_ts",
          headerName: t(lang, "dq.firstFrame"),
          minWidth: 88,
          flex: 1,
          valueFormatter: (p) => (p.value ? formatClock(String(p.value)) : "—"),
        },
        {
          field: "last_frame_ts",
          headerName: t(lang, "dq.lastFrame"),
          minWidth: 88,
          flex: 1,
          valueFormatter: (p) => (p.value ? formatClock(String(p.value)) : "—"),
        },
        {
          field: "first_foreign_ts",
          headerName: t(lang, "dq.firstForeign"),
          headerTooltip: (() => {
            const full = t(lang, "dq.firstForeign.full");
            return full !== "dq.firstForeign.full" ? full : t(lang, "dq.firstForeign");
          })(),
          minWidth: 72,
          width: 80,
          flex: 0,
          valueFormatter: (p) => (p.value ? formatClock(String(p.value)) : "—"),
        },
      ];
      if (showMedianLag) {
        cols.push({
          field: "median_latency_ms",
          headerName: t(lang, "dq.medianLatency"),
          minWidth: 96,
          flex: 1,
          type: "rightAligned",
          cellClass: "uc-num",
          valueFormatter: (p) => fmtMs(p.value as number | null, lang),
        });
      }
      cols.push({
        field: "fpm",
        headerName: t(lang, "dq.fpmSpark"),
        minWidth: 140,
        flex: 1,
        cellRenderer: SparkCell,
        sortable: false,
        filter: false,
      });
      return cols;
    },
    [lang, showMedianLag],
  );

  const trendOpt = useMemo(() => {
    const pts = trend.data?.body.data?.points || [];
    const xs = pts.map((p) => p.session_date || "");
    return {
      backgroundColor: "transparent",
      animation: false,
      grid: chartGrid({ right: 16, bottom: 36 }),
      tooltip: monoTooltip(colors),
      legend: chartLegend(colors, [
        "p50",
        "p95",
        t(lang, "dq.frames"),
        t(lang, "dq.disconnects"),
      ]),
      xAxis: { type: "category" as const, data: xs, axisLabel: categoryAxisLabel(colors) },
      yAxis: [
        valueAxis(colors, lang, "count", {
          splitLine: { lineStyle: { color: colors.grid } },
        }),
        valueAxis(colors, lang, "count", {
          splitLine: { show: false },
        }),
      ],
      series: [
        {
          name: "p50",
          type: "line" as const,
          data: pts.map((p) => p.p50_ms ?? null),
          showSymbol: false,
        },
        {
          name: "p95",
          type: "line" as const,
          data: pts.map((p) => p.p95_ms ?? null),
          showSymbol: false,
        },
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
    const p99 = Number(kpi.p99_ms ?? 0);
    const xMax = p99 > 0 ? p99 * 1.3 : undefined;
    const bins = latencyBins(d?.latency_histogram || [], xMax);
    return {
      backgroundColor: "transparent",
      animation: false,
      grid: chartGrid({ bottom: 28 }),
      tooltip: monoTooltip(colors),
      xAxis: {
        type: "category" as const,
        data: bins.map((b) => b.label),
        axisLabel: categoryAxisLabel(colors),
      },
      yAxis: valueAxis(colors, lang, "count", {
        splitLine: { lineStyle: { color: colors.grid } },
      }),
      series: [
        {
          type: "bar" as const,
          data: bins.map((b) => b.n),
          itemStyle: { color: colors.accent },
          barMaxWidth: 14,
        },
      ],
    };
  }, [d?.latency_histogram, colors, lang, kpi.p99_ms]);

  const fpmOpt = useMemo(() => {
    const rows = d?.frames_per_minute || [];
    const series = rows
      .map((r) => {
        const ms = r.ts ? Date.parse(String(r.ts)) : NaN;
        return Number.isFinite(ms) ? ([ms, r.n ?? 0] as [number, number]) : null;
      })
      .filter(Boolean) as [number, number][];
    return {
      backgroundColor: "transparent",
      animation: false,
      grid: chartGrid({ bottom: 48 }),
      tooltip: monoTooltip(colors, lang),
      dataZoom: timeDataZoom(),
      xAxis: { type: "time" as const, axisLabel: categoryAxisLabel(colors) },
      yAxis: valueAxis(colors, lang, "count", {
        splitLine: { lineStyle: { color: colors.grid } },
      }),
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
  }, [d?.frames_per_minute, colors, lang]);

  const kpiItems: { key: string; label: string; value: string; tip?: string }[] = [
    {
      key: "frames",
      label: t(lang, "dq.kpi.frames"),
      value: (kpi.frames ?? 0).toLocaleString(lang === "en" ? "en-US" : "vi-VN"),
      tip: t(lang, "dq.kpi.frames.tip"),
    },
    { key: "p50", label: t(lang, "dq.kpi.p50"), value: `${fmtMs(kpi.p50_ms, lang)} ms` },
    { key: "p95", label: t(lang, "dq.kpi.p95"), value: `${fmtMs(kpi.p95_ms, lang)} ms` },
    { key: "p99", label: t(lang, "dq.kpi.p99"), value: `${fmtMs(kpi.p99_ms, lang)} ms` },
    {
      key: "disc",
      label: t(lang, "dq.kpi.disconnects"),
      value: String(kpi.disconnects ?? 0),
    },
    {
      key: "gaps",
      label: t(lang, "dq.kpi.feedGaps"),
      value: String(kpi.feed_gaps ?? 0),
    },
    {
      key: "tok",
      label: t(lang, "dq.kpi.tokenRenewals"),
      value: String(kpi.token_renewals ?? 0),
    },
    {
      key: "ff",
      label: t(lang, "dq.kpi.firstFrame"),
      value: kpi.first_frame_ts ? formatClock(String(kpi.first_frame_ts)) : "—",
    },
    {
      key: "lf",
      label: t(lang, "dq.kpi.lastFrame"),
      value: kpi.last_frame_ts ? formatClock(String(kpi.last_frame_ts)) : "—",
    },
  ];

  return (
    <div className="uc-panel-stack" data-testid="dq-panel">
      <PanelTitleStrip
        lang={lang}
        title={t(lang, "nav.dq")}
        descKey="panel.desc.dq"
        dateSlot={date}
        quality={q.data?.body.quality || d?.quality}
        pending={q.isLoading}
      />
      {q.isLoading ? <PanelState lang={lang} kind="loading" /> : null}
      <div className="uc-dq-top-row" data-uc-section="dq-issues-kpi">
        <div className="uc-dq-issues uc-dq-issues--panel" data-testid="dq-issues">
          <strong className="uc-dq-block-title">{t(lang, "dq.issues")}</strong>
          <div className="uc-dq-issues-body">
            {/* Issues once: table only (no duplicate bullets). */}
            <table className="uc-dq-by-type" data-testid="dq-by-type" style={{ width: "100%" }}>
              <thead>
                <tr>
                  <th>{t(lang, "dq.byType")}</th>
                  <th className="uc-num">{t(lang, "col.count")}</th>
                </tr>
              </thead>
              <tbody>
                {[...main, ...(techOpen ? tech : [])].map((i) => {
                  const n = i.count ?? i.n ?? 0;
                  const code = i.issue_type || "—";
                  return (
                    <tr key={`t-${code}`}>
                      <td title={code}>{dqIssueSentence(lang, code, n)}</td>
                      <td className="uc-num">
                        {n.toLocaleString(lang === "en" ? "en-US" : "vi-VN")}
                      </td>
                    </tr>
                  );
                })}
                {main.length === 0 ? (
                  <tr>
                    <td colSpan={2} style={{ color: "var(--muted)" }}>
                      {whenLoaded(lang, q.isLoading, t(lang, "state.noData"))}
                    </td>
                  </tr>
                ) : null}
              </tbody>
            </table>
          </div>
          {tech.length ? (
            <div>
              <button
                type="button"
                data-testid="dq-tech-toggle"
                onClick={() => setTechOpen((v) => !v)}
                className="uc-dq-tech-btn"
              >
                {t(lang, "dq.technical")} ({tech.length})
              </button>
              {techOpen ? (
                <ul className="uc-dq-tech-list">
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
        <div className="uc-dq-kpi" data-testid="dq-kpi">
          <strong className="uc-dq-block-title">{t(lang, "dq.kpi.title")}</strong>
          <dl className="uc-dq-kpi-grid">
            {kpiItems.map((it) => (
              <div key={it.key} className="uc-dq-kpi-item" title={it.tip || it.label}>
                <dt>{it.label}</dt>
                <dd className="uc-num">{whenLoaded(lang, q.isLoading, it.value)}</dd>
              </div>
            ))}
          </dl>
        </div>
      </div>
      <div
        className="uc-chart-row"
        data-uc-section="dq-hist-fpm"
        style={{ flex: "1 0 260px", minHeight: 260 }}
      >
        <div className="uc-chart-host">
          <ChartFrame
            lang={lang}
            title={t(lang, "dq.latencyHist")}
            option={histOpt}
            loading={q.isLoading}
            fill
            exportName={`dq-latency-${date}`}
          />
        </div>
        <div className="uc-chart-host" data-testid="dq-frames-per-min">
          <ChartFrame
            lang={lang}
            title={t(lang, "dq.framesPerMin")}
            option={fpmOpt}
            loading={q.isLoading}
            fill
            exportName={`dq-fpm-${date}`}
          />
        </div>
      </div>
      <div
        className="uc-chart-host"
        data-uc-section="dq-trend"
        data-testid="dq-trend"
        style={{ flex: "1 0 260px", minHeight: 260 }}
      >
        <ChartFrame
          lang={lang}
          title={t(lang, "dq.trend")}
          option={trendOpt}
          loading={trend.isLoading}
          fill
          exportName="dq-trend"
        />
      </div>
      <strong style={{ padding: "0 10px", fontFamily: "var(--font-ui)" }}>
        {t(lang, "dq.perSymbol")}
      </strong>
      <div
        className="ag-theme-uc"
        data-uc-section="dq-per-symbol"
        data-testid="dq-per-symbol"
        style={{
          flex: "0 0 auto",
          width: "100%",
          height: Math.min(24 + 22 * Math.max((d?.per_symbol || []).length, 1) + 4, 200),
        }}
      >
        <AgGridReact<SymRow>
          theme={theme}
          rowData={d?.per_symbol || []}
          loading={q.isLoading}
          columnDefs={symCols}
          defaultColDef={gridDefaultColDef}
          key={lang} // AG Grid reads localeText only at creation
          localeText={gridLocaleText(lang)}
          onGridSizeChanged={(e) => fitAgGridToViewport(e.api)}
          onFirstDataRendered={(e) => fitAgGridToViewport(e.api)}
        />
      </div>
    </div>
  );
}
