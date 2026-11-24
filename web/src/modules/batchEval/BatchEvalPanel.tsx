import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiGet } from "../../api/client";
import { PanelTitleStrip } from "../../components/PanelTitleStrip";
import { PanelState } from "../../components/PanelState";
import { ChartFrame } from "../../components/ChartFrame";
import { t } from "../../i18n";
import type { Lang } from "../../state/prefs";
import {
  cssChartColors,
  chartGrid,
  chartLegend,
  monoTooltip,
  valueAxis,
  categoryAxisLabel,
} from "../../charts/ucChart";

type BatchRun = {
  run_id?: string;
  dates?: string[];
  date_from?: string | null;
  date_to?: string | null;
  seed?: number | null;
  n_orders?: number | null;
};

type BatchList = {
  runs?: BatchRun[];
  how_to?: string;
};

type BucketRow = {
  name?: string;
  bucket?: string;
  n?: number;
  bias_bps?: number;
  bias?: number;
  coverage?: number;
  refused_share?: number;
};

type BatchData = {
  buckets?: BucketRow[];
  bias?: number | { mean?: number };
  coverage?: number | { pct?: number };
  refused_share?: number;
  dates?: string[];
  seed?: number;
  n?: number;
  run_id?: string;
};

function fmt2(v: number | null | undefined): string {
  if (v == null || Number.isNaN(Number(v))) return "—";
  return Number(v).toFixed(2);
}

function dedupeBuckets(raw: BucketRow[]): BucketRow[] {
  const seen = new Set<string>();
  const out: BucketRow[] = [];
  for (const b of raw) {
    const name = String(b.name || b.bucket || "");
    if (!name || seen.has(name)) continue;
    seen.add(name);
    out.push(b);
  }
  return out;
}

export function BatchEvalPanel({
  lang,
  runId: runIdProp,
  refreshKey,
}: {
  lang: Lang;
  runId?: string;
  refreshKey: number;
}) {
  const [selected, setSelected] = useState(runIdProp || "");
  const list = useQuery({
    queryKey: ["batch-list", refreshKey],
    queryFn: () => apiGet<BatchList>("/batch-eval"),
  });
  const runs = list.data?.body.data?.runs || [];
  const howTo =
    list.data?.body.data?.how_to ||
    "make batch-eval DATES=2026-11-16,2026-11-17 N=300 SEED=42";

  useEffect(() => {
    if (selected) return;
    if (runIdProp) {
      setSelected(runIdProp);
      return;
    }
    const latest = runs[0]?.run_id;
    if (latest) setSelected(latest);
  }, [runs, selected, runIdProp]);

  const q = useQuery({
    queryKey: ["batch", selected, refreshKey],
    queryFn: () => apiGet<BatchData>(`/batch-eval/${encodeURIComponent(selected)}`),
    enabled: !!selected,
  });
  const d = q.data?.body.data;
  const bias = typeof d?.bias === "number" ? d.bias : d?.bias?.mean;
  const coverage = typeof d?.coverage === "number" ? d.coverage : d?.coverage?.pct;
  const buckets = useMemo(() => dedupeBuckets(d?.buckets || []), [d?.buckets]);
  const colors = useMemo(() => cssChartColors(), []);

  const biasChart = useMemo(() => {
    const names = buckets.map((b) => String(b.name || b.bucket || ""));
    const vals = buckets.map((b) => Number(b.bias_bps ?? b.bias ?? 0));
    return {
      backgroundColor: "transparent",
      animation: false,
      grid: chartGrid(),
      tooltip: monoTooltip(colors, lang, { Bias: "bps" }),
      legend: chartLegend(colors, ["Bias"]),
      xAxis: {
        type: "category" as const,
        data: names,
        axisLabel: { ...categoryAxisLabel(colors), rotate: 30 },
      },
      yAxis: valueAxis(colors, lang, "bps", {
        splitLine: { lineStyle: { color: colors.grid } },
      }),
      series: [
        {
          name: "Bias",
          type: "bar" as const,
          data: vals,
          itemStyle: { color: colors.accent },
        },
      ],
    };
  }, [buckets, colors, lang]);

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%" }}>
      <PanelTitleStrip
        lang={lang}
        title={t(lang, "batch.title")}
        descKey="panel.desc.batch"
        quality={q.data?.body.quality || list.data?.body.quality}
        runId={q.data?.body.run_id || selected || undefined}
        configHash={q.data?.body.engine_config_hash}
      />
      {list.isLoading ? <PanelState lang={lang} kind="loading" /> : null}
      {!list.isLoading && runs.length === 0 ? (
        <div
          data-testid="batch-howto"
          style={{ padding: 12, fontFamily: "var(--font-ui)", fontSize: 13 }}
        >
          <p style={{ marginTop: 0 }}>{t(lang, "batch.empty")}</p>
          <pre
            style={{
              margin: 0,
              padding: 10,
              background: "var(--panel)",
              borderLeft: "3px solid var(--accent)",
              fontFamily: "var(--font-mono)",
              fontSize: 12,
              whiteSpace: "pre-wrap",
            }}
          >
            {howTo}
          </pre>
        </div>
      ) : null}
      {runs.length > 0 ? (
        <div style={{ padding: "6px 10px", fontFamily: "var(--font-ui)", fontSize: 12 }}>
          <label>
            {t(lang, "batch.run")}{" "}
            <select
              value={selected}
              onChange={(e) => setSelected(e.target.value)}
              data-testid="batch-run-select"
              style={{ fontFamily: "var(--font-mono)", minWidth: 280 }}
            >
              {runs.map((r) => {
                const id = r.run_id || "";
                const range =
                  r.date_from && r.date_to && r.date_from !== r.date_to
                    ? `${r.date_from}…${r.date_to}`
                    : r.date_from || (r.dates || []).join(",") || "—";
                const seed = r.seed != null ? `seed ${r.seed}` : "";
                const n = r.n_orders != null ? `n=${r.n_orders}` : "";
                return (
                  <option key={id} value={id}>
                    {[range, seed, n].filter(Boolean).join(" · ")}
                  </option>
                );
              })}
            </select>
          </label>
        </div>
      ) : null}
      {selected && q.isLoading ? <PanelState lang={lang} kind="loading" /> : null}
      {selected && q.isError ? <PanelState lang={lang} kind="error" /> : null}
      {d ? (
        <div style={{ padding: 8, display: "flex", flexDirection: "column", gap: 8, minHeight: 0, flex: 1 }}>
          <table
            style={{ borderCollapse: "collapse", fontFamily: "var(--font-mono)", width: "100%" }}
            data-testid="batch-totals"
          >
            <tbody>
              <tr>
                <td style={{ padding: 4, color: "var(--muted)" }}>Bias (bps)</td>
                <td style={{ padding: 4, textAlign: "right" }}>{fmt2(bias)}</td>
              </tr>
              <tr>
                <td style={{ padding: 4, color: "var(--muted)" }}>Coverage</td>
                <td style={{ padding: 4, textAlign: "right" }}>{fmt2(coverage)}</td>
              </tr>
              <tr>
                <td style={{ padding: 4, color: "var(--muted)" }}>Refused share</td>
                <td style={{ padding: 4, textAlign: "right" }}>{fmt2(d.refused_share)}</td>
              </tr>
            </tbody>
          </table>
          {buckets.length ? (
            <>
              <table
                style={{ borderCollapse: "collapse", width: "100%" }}
                data-testid="batch-buckets"
              >
                <thead>
                  <tr>
                    <th style={{ textAlign: "left", borderBottom: "1px solid var(--grid)" }}>
                      Bucket
                    </th>
                    <th style={{ textAlign: "right", borderBottom: "1px solid var(--grid)" }}>n</th>
                    <th style={{ textAlign: "right", borderBottom: "1px solid var(--grid)" }}>
                      Bias (bps)
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {buckets.slice(0, 40).map((b) => {
                    const name = String(b.name || b.bucket || "—");
                    return (
                      <tr key={name}>
                        <td style={{ borderBottom: "1px solid var(--grid)", padding: 4 }}>
                          {name}
                        </td>
                        <td
                          style={{
                            borderBottom: "1px solid var(--grid)",
                            padding: 4,
                            textAlign: "right",
                            fontFamily: "var(--font-mono)",
                          }}
                        >
                          {b.n ?? "—"}
                        </td>
                        <td
                          style={{
                            borderBottom: "1px solid var(--grid)",
                            padding: 4,
                            textAlign: "right",
                            fontFamily: "var(--font-mono)",
                          }}
                        >
                          {fmt2(b.bias_bps ?? b.bias)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              <div
                className="uc-chart-host"
                data-testid="batch-bias-chart"
                style={{ flex: "1 1 220px", minHeight: 200 }}
              >
                <ChartFrame
                  lang={lang}
                  title={lang === "en" ? "Bias by bucket (bps)" : "Bias theo bucket (bps)"}
                  option={biasChart}
                  fill
                  exportName="batch-bias-by-bucket"
                />
              </div>
            </>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
