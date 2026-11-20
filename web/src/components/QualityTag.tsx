import type { Quality } from "../api/types";

const colors: Record<string, string> = {
  OK: "var(--muted)",
  DEGRADED: "var(--warn)",
  STALE: "var(--stale)",
  NO_DATA: "var(--down)",
};

export function QualityTag({
  quality,
  stageHint,
  dqFlags,
}: {
  quality?: Quality | string | null;
  stageHint?: string | null;
  dqFlags?: string[] | null;
}) {
  if (!quality) {
    return <span style={{ color: "var(--muted)", fontFamily: "var(--font-mono)" }}>—</span>;
  }
  const q = quality;
  const tip = [stageHint, ...(dqFlags || [])].filter(Boolean).join(" · ");
  return (
    <span
      title={tip || undefined}
      style={{
        borderLeft: `1px solid ${colors[q] || "var(--muted)"}`,
        paddingLeft: 4,
        color: colors[q] || "var(--muted)",
        fontFamily: "var(--font-mono)",
      }}
    >
      {q}
    </span>
  );
}
