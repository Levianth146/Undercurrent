import { QualityTag } from "./QualityTag";
import type { Quality } from "../api/types";
import { t } from "../i18n";
import type { Lang } from "../state/prefs";
import { MetricTip } from "./MetricTip";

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
  const hash8 = configHash ? configHash.slice(0, 8) : "—";
  return (
    <div>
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
        }}
      >
        <strong style={{ fontWeight: 600 }}>{title}</strong>
        {dateSlot ? (
          <span style={{ color: "var(--muted)", fontFamily: "var(--font-mono)" }}>{dateSlot}</span>
        ) : null}
        <QualityTag quality={quality} stageHint={stageHint} dqFlags={dqFlags} />
        <MetricTip lang={lang} tipKey="tip.quality" />
        <span style={{ fontFamily: "var(--font-mono)", color: "var(--muted)" }}>
          {runId || "—"}
        </span>
        <span style={{ fontFamily: "var(--font-mono)", color: "var(--muted)" }}>{hash8}</span>
      </div>
      {descKey ? (
        <div
          style={{
            padding: "2px 8px",
            color: "var(--muted)",
            fontSize: 11,
            borderBottom: "1px solid var(--grid)",
            background: "var(--panel)",
          }}
        >
          {t(lang, descKey)}
        </div>
      ) : null}
    </div>
  );
}
