import { useQuery } from "@tanstack/react-query";
import { apiGet } from "../../api/client";
import { PanelTitleStrip } from "../../components/PanelTitleStrip";
import { DisclaimerFooter } from "../../components/DisclaimerFooter";
import { PanelState } from "../../components/PanelState";
import { t } from "../../i18n";
import type { Lang } from "../../state/prefs";

type BatchData = {
  buckets?: { name?: string; n?: number; bias_bps?: number }[];
  bias?: number | { mean?: number };
  coverage?: number | { pct?: number };
  refused_share?: number;
};

export function BatchEvalPanel({
  lang,
  runId,
  refreshKey,
}: {
  lang: Lang;
  runId: string;
  refreshKey: number;
}) {
  const q = useQuery({
    queryKey: ["batch", runId, refreshKey],
    queryFn: () => apiGet<BatchData>(`/batch-eval/${encodeURIComponent(runId)}`),
    enabled: !!runId,
  });
  const d = q.data?.body.data;
  const bias = typeof d?.bias === "number" ? d.bias : d?.bias?.mean;
  const coverage = typeof d?.coverage === "number" ? d.coverage : d?.coverage?.pct;
  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%" }}>
      <PanelTitleStrip
        lang={lang}
        title={t(lang, "batch.title")}
        descKey="panel.desc.batch"
        quality={q.data?.body.quality}
        runId={q.data?.body.run_id || runId}
        configHash={q.data?.body.engine_config_hash}
      />
      {!runId ? <PanelState lang={lang} kind="noData" /> : null}
      {q.isLoading ? <PanelState lang={lang} kind="loading" /> : null}
      {q.isError ? <PanelState lang={lang} kind="error" /> : null}
      {d ? (
        <div style={{ padding: 8 }}>
          <table style={{ borderCollapse: "collapse", fontFamily: "var(--font-mono)", width: "100%" }}>
            <tbody>
              <tr>
                <td style={{ padding: 4, color: "var(--muted)" }}>Bias (bps)</td>
                <td style={{ padding: 4, textAlign: "right" }}>{bias ?? "—"}</td>
              </tr>
              <tr>
                <td style={{ padding: 4, color: "var(--muted)" }}>Coverage</td>
                <td style={{ padding: 4, textAlign: "right" }}>{coverage ?? "—"}</td>
              </tr>
              <tr>
                <td style={{ padding: 4, color: "var(--muted)" }}>Refused share</td>
                <td style={{ padding: 4, textAlign: "right" }}>{d.refused_share ?? "—"}</td>
              </tr>
            </tbody>
          </table>
          {(d.buckets || []).length ? (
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
                {(d.buckets || []).map((b, i) => (
                  <tr key={i}>
                    <td style={{ borderBottom: "1px solid var(--grid)", padding: 4 }}>
                      {b.name || "—"}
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
                      {b.bias_bps ?? "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : null}
        </div>
      ) : null}
      <DisclaimerFooter lang={lang} />
    </div>
  );
}
