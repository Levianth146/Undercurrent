import { QualityTag } from "./QualityTag";
import type { Quality } from "../api/types";
import { t } from "../i18n";
import type { Lang } from "../state/prefs";
import { MetricTip } from "./MetricTip";

function shortRunId(runId: string | null | undefined): string {
  if (!runId) return "—";
  // Prefer trailing hex/digit segment; never surface snake_case labels (batch_accuracy…)
  const parts = runId.split(/[-_./]/);
  for (let i = parts.length - 1; i >= 0; i--) {
    const p = parts[i] || "";
    if (/^[0-9a-f]{8,}$/i.test(p)) return p.slice(0, 12);
    if (/^\d{10,}$/.test(p)) return p.slice(0, 12);
  }
  if (/[a-z]+_[a-z]+/i.test(runId)) return "—";
  const last = parts[parts.length - 1] || runId;
  if (last.length >= 8) return last.slice(0, 12);
  return runId.length > 16 ? `${runId.slice(0, 14)}…` : runId;
}

export function PanelTitleStrip({
  lang,
  title,
  descKey,
  dateSlot,
  quality,
  runId,
  configHash,
  stageHint,
  dqFlags,
}: {
  lang: Lang;
  title: string;
  descKey?: string;
  dateSlot?: string;
  quality?: Quality | string | null;
  runId?: string | null;
  configHash?: string | null;
  stageHint?: string | null;
  dqFlags?: string[] | null;
}) {
  const runShort = shortRunId(runId);
  const qualityTip = configHash
    ? `${t(lang, "tip.quality")}\n${t(lang, "tip.configHash")}: ${configHash}`
    : undefined;
  return (
    <div data-testid="panel-title">
      <div
        style={{
          height: 22,
          display: "flex",
          alignItems: "center",
          gap: 8,
          padding: "0 8px",
          borderBottom: "1px solid var(--grid)",
          background: "var(--panel)",
          fontSize: 12,
          whiteSpace: "nowrap",
          overflow: "hidden",
        }}
      >
        <strong style={{ fontWeight: 600, flexShrink: 0 }}>{title}</strong>
        {dateSlot ? (
          <span
            style={{
              color: "var(--muted)",
              fontFamily: "var(--font-mono)",
              overflow: "hidden",
              textOverflow: "ellipsis",
            }}
            title={dateSlot}
          >
            {dateSlot}
          </span>
        ) : null}
        <QualityTag quality={quality} stageHint={stageHint} dqFlags={dqFlags} lang={lang} />
        <MetricTip lang={lang} tipKey="tip.quality" title={qualityTip} />
        <span
          title={runId || undefined}
          onClick={() => {
            if (runId) void navigator.clipboard?.writeText(runId);
          }}
          style={{
            fontFamily: "var(--font-mono)",
            color: "var(--muted)",
            cursor: runId ? "pointer" : "default",
            overflow: "hidden",
            textOverflow: "ellipsis",
            maxWidth: 120,
          }}
        >
          {runShort}
        </span>
      </div>
      {descKey ? (
        <div
          style={{
            padding: "2px 8px",
            color: "var(--muted)",
            fontSize: 11,
            borderBottom: "1px solid var(--grid)",
            background: "var(--panel)",
            whiteSpace: "nowrap",
            overflow: "hidden",
            textOverflow: "ellipsis",
            fontFamily: "var(--font-ui)",
          }}
          title={t(lang, descKey)}
        >
          {t(lang, descKey)}
        </div>
      ) : null}
    </div>
  );
}
