import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiGet } from "../../api/client";
import { PanelTitleStrip } from "../../components/PanelTitleStrip";
import { PanelState } from "../../components/PanelState";
import { t } from "../../i18n";
import type { Lang } from "../../state/prefs";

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

type BatchData = {
  buckets?: { name?: string; bucket?: string; n?: number; bias_bps?: number; bias?: number }[];
  bias?: number | { mean?: number };
  coverage?: number | { pct?: number };
  refused_share?: number;
  dates?: string[];
  seed?: number;
  n?: number;
  run_id?: string;
};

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
  const buckets = (d?.buckets || []) as {
    name?: string;
    bucket?: string;
    n?: number;
    bias_bps?: number;
    bias?: number;
  }[];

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
        <div style={{ padding: 8 }}>
          <table style={{ borderCollapse: "collapse", fontFamily: "var(--font-mono)", width: "100%" }}>
            <tbody>
              <tr>
                <td style={{ padding: 4, color: "var(--muted)" }}>Bias (bps)</td>
                <td style={{ padding: 4, textAlign: "right" }}>
                  {bias != null ? Number(bias).toFixed(3) : "—"}
                </td>
              </tr>
              <tr>
                <td style={{ padding: 4, color: "var(--muted)" }}>Coverage</td>
                <td style={{ padding: 4, textAlign: "right" }}>
                  {coverage != null ? Number(coverage).toFixed(3) : "—"}
                </td>
              </tr>
              <tr>
                <td style={{ padding: 4, color: "var(--muted)" }}>Refused share</td>
                <td style={{ padding: 4, textAlign: "right" }}>{d.refused_share ?? "—"}</td>
              </tr>
            </tbody>
          </table>
          {buckets.length ? (
            <table style={{ borderCollapse: "collapse", marginTop: 12, width: "100%" }}>
              <thead>
                <tr>
                  <th style={{ textAlign: "left", borderBottom: "1px solid var(--grid)" }}>Bucket</th>
                  <th style={{ textAlign: "right", borderBottom: "1px solid var(--grid)" }}>n</th>
                  <th style={{ textAlign: "right", borderBottom: "1px solid var(--grid)" }}>
                    Bias (bps)
                  </th>
                </tr>
              </thead>
              <tbody>
                {buckets.slice(0, 40).map((b, i) => (
                  <tr key={i}>
                    <td style={{ borderBottom: "1px solid var(--grid)", padding: 4 }}>
                      {b.name || b.bucket || "—"}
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
                      {b.bias_bps ?? b.bias ?? "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
