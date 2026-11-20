import { useQuery } from "@tanstack/react-query";
import { apiGet } from "../../api/client";
import { PanelTitleStrip } from "../../components/PanelTitleStrip";
import { DisclaimerFooter } from "../../components/DisclaimerFooter";
import { PanelState } from "../../components/PanelState";
import { t } from "../../i18n";
import type { Lang } from "../../state/prefs";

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
    queryFn: () => apiGet<Record<string, unknown>>(`/batch-eval/${encodeURIComponent(runId)}`),
    enabled: !!runId,
  });
  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%" }}>
      <PanelTitleStrip
        title={t(lang, "batch.title")}
        quality={q.data?.body.quality}
        runId={q.data?.body.run_id || runId}
        configHash={q.data?.body.engine_config_hash}
      />
      {!runId ? <PanelState lang={lang} kind="noData" /> : null}
      {q.isLoading ? <PanelState lang={lang} kind="loading" /> : null}
      {q.isError ? <PanelState lang={lang} kind="error" /> : null}
      <pre style={{ padding: 8, fontFamily: "var(--font-mono)", whiteSpace: "pre-wrap" }}>
        {q.data
          ? JSON.stringify(
              {
                buckets: (q.data.body.data as { buckets?: unknown })?.buckets,
                bias: (q.data.body.data as { bias?: unknown })?.bias,
                coverage: (q.data.body.data as { coverage?: unknown })?.coverage,
                refused_share: (q.data.body.data as { refused_share?: unknown })?.refused_share,
              },
              null,
              2,
            )
          : null}
      </pre>
      <DisclaimerFooter lang={lang} />
    </div>
  );
}
