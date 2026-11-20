import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiGet } from "../../api/client";
import { PanelTitleStrip } from "../../components/PanelTitleStrip";
import { PanelState } from "../../components/PanelState";
import { ChartFrame } from "../../components/ChartFrame";
import { t } from "../../i18n";
import type { Lang } from "../../state/prefs";
import { cssChartColors, monoTooltip, timeDataZoom } from "../../charts/ucChart";
import { dqIssueSentence, isTechnicalIssue } from "./dqCatalog";

type Issue = { issue_type?: string; severity?: string; count?: number; n?: number };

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
  const q = useQuery({
    queryKey: ["dq-full", date, refreshKey],
    queryFn: () => apiGet<DqData>(`/dq/${date}`),
  });
  const d = q.data?.body.data;
  const colors = useMemo(() => cssChartColors(), []);
  const issues = d?.issues || [];
  const main = issues.filter((i) => !isTechnicalIssue(i.issue_type));
  const tech = issues.filter((i) => isTechnicalIssue(i.issue_type));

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
      grid: { left: 44, right: 12, top: 16, bottom: 48 },
      tooltip: monoTooltip(colors),
      dataZoom: timeDataZoom(),
      xAxis: { type: "time" as const, axisLabel: { color: colors.muted, fontSize: 10 } },
      yAxis: {
        type: "value" as const,
        axisLabel: { color: colors.muted, fontSize: 10 },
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
      <div style={{ padding: "0 10px", display: "flex", flexDirection: "column", gap: 12 }}>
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
        <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
          <div style={{ flex: 1, minWidth: 280 }}>
            <ChartFrame
              lang={lang}
              title={t(lang, "dq.latencyHist")}
              option={histOpt}
              height={180}
              exportName={`dq-latency-${date}`}
            />
          </div>
          <div style={{ flex: 1, minWidth: 280 }}>
            <ChartFrame
              lang={lang}
              title={t(lang, "dq.framesPerMin")}
              option={fpmOpt}
              height={180}
              exportName={`dq-fpm-${date}`}
            />
          </div>
        </div>
      </div>
    </div>
  );
}
