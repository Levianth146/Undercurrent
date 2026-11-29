import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiGet } from "../../api/client";
import { PanelTitleStrip } from "../../components/PanelTitleStrip";
import { PanelState } from "../../components/PanelState";
import { ChartFrame } from "../../components/ChartFrame";
import { t } from "../../i18n";
import type { Lang } from "../../state/prefs";
import { formatBps } from "../../format/bps";
import { formatPct } from "../../format/pct";
import { tidyPercent, tidySummary } from "./summaryText";
import {
  useChartColors,
  chartGrid,
  chartLegend,
  monoTooltip,
  valueAxis,
  categoryAxisLabel,
} from "../../charts/ucChart";

type BatchRun = {
  run_id?: string;
  label?: string;
  label_en?: string;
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
  label?: string;
  label_en?: string;
  conclusion_vi?: string | null;
  conclusion_en?: string | null;
};

function fmt2(v: number | null | undefined, lang: Lang): string {
  if (v == null || Number.isNaN(Number(v))) return "—";
  return Number(v).toLocaleString(lang === "en" ? "en-US" : "vi-VN", {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  });
}

/** Bucket lower bound ≥ 25 (names like ``[25%,∞)`` — no "ADV" token). */
function isAdv25Bucket(name: string): boolean {
  const m = String(name).match(/[\[≥>=]\s*(\d+(?:[.,]\d+)?)\s*%?/);
  if (!m) return false;
  const lo = Number(String(m[1]).replace(",", "."));
  return Number.isFinite(lo) && lo >= 25;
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
  const colors = useChartColors();

  const conclusion = useMemo(() => {
    const fromApi = lang === "en" ? d?.conclusion_en : d?.conclusion_vi;
    if (fromApi) return fromApi;
    // Fallback mirror of api.insight.batch.batch_conclusion
    if (bias == null && coverage == null) return null;
    const cov =
      coverage == null ? null : Number(coverage) > 1.5 ? Number(coverage) / 100 : Number(coverage);
    const advBucket = buckets.find((b) =>
      isAdv25Bucket(String(b.name || b.bucket || "")),
    );
    const b = Number(
      advBucket != null ? (advBucket.bias_bps ?? advBucket.bias ?? bias) : bias,
    );
    if (!Number.isFinite(b) && cov == null) return null;
    const parts: string[] = [];
    if (cov != null && cov < 0.5) {
      parts.push(
        lang === "en"
          ? `in-band rate ${formatPct(cov, lang, { asFraction: true, digits: 0 })} — model poorly calibrated`
          : `tỷ lệ nằm trong dải ${formatPct(cov, lang, { asFraction: true, digits: 0 })} — mô hình hiệu chỉnh kém`,
      );
    }
    if (Number.isFinite(b)) {
      if (b < -0.5) {
        parts.push(
          lang === "en"
            ? `bias ${formatBps(b, lang)} bps at ≥25% ADV = over-forecast for large orders (bias = realized − forecast)`
            : `độ lệch ${formatBps(b, lang)} bps ở nhóm ≥25 % ADV = dự báo cao hơn thực tế cho lệnh lớn (độ lệch = IS thực hiện − dự báo)`,
        );
      } else if (b > 0.5) {
        parts.push(
          lang === "en"
            ? `bias ${formatBps(b, lang)} bps at ≥25% ADV = under-forecast`
            : `độ lệch ${formatBps(b, lang)} bps ở nhóm ≥25 % ADV = dự báo thấp hơn thực tế`,
        );
      }
    }
    return parts.length ? parts.join("; ") + "." : null;
  }, [bias, buckets, coverage, d, lang]);

  const biasChart = useMemo(() => {
    const names = buckets.map((b) => tidyPercent(String(b.name || b.bucket || "")));
    const vals = buckets.map((b) => Number(b.bias_bps ?? b.bias ?? 0));
    return {
      backgroundColor: "transparent",
      animation: false,
      grid: chartGrid(),
      tooltip: monoTooltip(colors, lang, {
        [t(lang, "batch.biasBps")]: "bps",
      }),
      legend: chartLegend(colors, [t(lang, "batch.biasBps")]),
      xAxis: {
        type: "category" as const,
        data: names,
        // every bucket is labelled; none may be dropped to avoid overlap
        axisLabel: { ...categoryAxisLabel(colors), rotate: 0, interval: 0, hideOverlap: false },
      },
      yAxis: valueAxis(colors, lang, "bps", {
        splitLine: { lineStyle: { color: colors.grid } },
      }),
      series: [
        {
          name: t(lang, "batch.biasBps"),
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
        pending={list.isLoading || q.isLoading}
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
              fontFamily: "var(--font-num)",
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
              style={{ fontFamily: "var(--font-num)", minWidth: 280 }}
            >
              {runs.map((r) => {
                const id = r.run_id || "";
                const fmtDay = (iso: string) => {
                  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
                  return m ? `${Number(m[3])}/${Number(m[2])}` : iso;
                };
                let range = "—";
                if (r.date_from && r.date_to && r.date_from !== r.date_to) {
                  range =
                    lang === "vi"
                      ? `${fmtDay(r.date_from)}–${fmtDay(r.date_to)}`
                      : `${r.date_from}…${r.date_to}`;
                } else if (r.date_from) {
                  range = lang === "vi" ? fmtDay(r.date_from) : r.date_from;
                } else if (r.dates?.length) {
                  range = r.dates.join(",");
                }
                const n =
                  r.n_orders != null
                    ? lang === "vi"
                      ? `${r.n_orders} lệnh thử`
                      : `n=${r.n_orders}`
                    : "";
                const apiLabel = lang === "en" ? r.label_en : r.label;
                const label = apiLabel || [range, n].filter(Boolean).join(" · ") || id;
                return (
                  <option key={id} value={id} title={id}>
                    {label}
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
          <dl
            className="uc-batch-kpi"
            data-testid="batch-totals"
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(3, minmax(0, 1fr))",
              gap: 8,
              margin: 0,
            }}
          >
            <div className="uc-batch-kpi-item" style={{ border: "1px solid var(--grid)", padding: "6px 8px" }}>
              <dt style={{ margin: 0, fontSize: 11, color: "var(--muted)", fontFamily: "var(--font-ui)" }}>
                {t(lang, "batch.biasBps")}
              </dt>
              <dd style={{ margin: "4px 0 0", fontFamily: "var(--font-num)", fontSize: 13 }}>
                {bias == null ? "—" : formatBps(bias, lang)}
              </dd>
            </div>
            <div className="uc-batch-kpi-item" style={{ border: "1px solid var(--grid)", padding: "6px 8px" }}>
              <dt style={{ margin: 0, fontSize: 11, color: "var(--muted)", fontFamily: "var(--font-ui)" }}>
                {t(lang, "batch.coveragePct")}
              </dt>
              <dd style={{ margin: "4px 0 0", fontFamily: "var(--font-num)", fontSize: 13 }}>
                {coverage == null
                  ? "—"
                  : formatPct(Number(coverage), lang, {
                      asFraction: coverage <= 1,
                      digits: 1,
                    })}
              </dd>
            </div>
            <div className="uc-batch-kpi-item" style={{ border: "1px solid var(--grid)", padding: "6px 8px" }}>
              <dt style={{ margin: 0, fontSize: 11, color: "var(--muted)", fontFamily: "var(--font-ui)" }}>
                {t(lang, "batch.refusedPct")}
              </dt>
              <dd style={{ margin: "4px 0 0", fontFamily: "var(--font-num)", fontSize: 13 }}>
                {d.refused_share == null
                  ? "—"
                  : formatPct(Number(d.refused_share), lang, {
                      asFraction: Number(d.refused_share) <= 1,
                      digits: 1,
                    })}
              </dd>
            </div>
          </dl>
          {conclusion ? (
            <p
              data-testid="batch-conclusion"
              style={{ margin: 0, fontFamily: "var(--font-ui)", fontSize: 12, color: "var(--text)" }}
            >
              {tidySummary(conclusion)}
            </p>
          ) : null}
          {buckets.length ? (
            <div className="uc-batch-buckets">
              <table
                style={{ borderCollapse: "collapse", width: "100%", alignSelf: "start" }}
                data-testid="batch-buckets"
              >
                <thead>
                  <tr>
                    <th style={{ textAlign: "left", borderBottom: "1px solid var(--grid)" }}>
                      {lang === "en" ? "Bucket" : "Nhóm"}
                    </th>
                    <th style={{ textAlign: "right", borderBottom: "1px solid var(--grid)" }}>n</th>
                    <th style={{ textAlign: "right", borderBottom: "1px solid var(--grid)" }}>
                      {t(lang, "batch.biasBps")}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {buckets.slice(0, 40).map((b) => {
                    const name = tidyPercent(String(b.name || b.bucket || "—"));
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
                            fontFamily: "var(--font-num)",
                          }}
                        >
                          {b.n ?? "—"}
                        </td>
                        <td
                          style={{
                            borderBottom: "1px solid var(--grid)",
                            padding: 4,
                            textAlign: "right",
                            fontFamily: "var(--font-num)",
                          }}
                        >
                          {fmt2(b.bias_bps ?? b.bias, lang)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              <div
                className="uc-chart-host"
                data-testid="batch-bias-chart"
              >
                <ChartFrame
                  lang={lang}
                  title={t(lang, "batch.biasByBucket")}
                  option={biasChart}
                  fill
                  exportName="batch-bias-by-bucket"
                />
              </div>
            </div>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
