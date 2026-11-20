import { QualityTag } from "./QualityTag";
import type { Quality } from "../api/types";

export function PanelTitleStrip({
  title,
  dateSlot,
  quality,
  runId,
  configHash,
  stageHint,
  dqFlags,
}: {
  title: string;
  dateSlot?: string;
  quality?: Quality | string | null;
  runId?: string | null;
  configHash?: string | null;
  stageHint?: string | null;
  dqFlags?: string[] | null;
}) {
  const hash8 = configHash ? configHash.slice(0, 8) : "—";
  return (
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
      {dateSlot ? <span style={{ color: "var(--muted)" }}>{dateSlot}</span> : null}
      <QualityTag quality={quality} stageHint={stageHint} dqFlags={dqFlags} />
      <span style={{ fontFamily: "var(--font-mono)", color: "var(--muted)" }}>
        {runId || "—"}
      </span>
      <span style={{ fontFamily: "var(--font-mono)", color: "var(--muted)" }}>{hash8}</span>
    </div>
  );
}
