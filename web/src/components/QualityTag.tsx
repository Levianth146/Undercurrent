import type { Quality } from "../api/types";

const colors: Record<string, string> = {
  OK: "var(--muted)",
  DEGRADED: "var(--warn)",
  STALE: "var(--stale)",
  NO_DATA: "var(--down)",
  FAILED: "var(--down)",
  PENDING_RERUN: "var(--accent)",
};

/** Human label; PENDING_RERUN → "cần chạy lại" (vi) / "needs re-run" (en). */
export function qualityLabel(quality: string, lang: "vi" | "en" = "vi"): string {
  if (quality === "PENDING_RERUN") {
    return lang === "en" ? "needs re-run" : "cần chạy lại";
  }
  return quality;
}

export function QualityTag({
  quality,
  stageHint,
  dqFlags,
  lang = "vi",
}: {
  quality?: Quality | string | null;
  stageHint?: string | null;
  dqFlags?: string[] | null;
  lang?: "vi" | "en";
}) {
  if (!quality) {
    return <span style={{ color: "var(--muted)", fontFamily: "var(--font-mono)" }}>—</span>;
  }
  const q = quality;
  const tip = [stageHint, ...(dqFlags || [])].filter(Boolean).join(" · ") || q;
  return (
    <span
      title={tip}
      style={{
        borderLeft: `1px solid ${colors[q] || "var(--muted)"}`,
        paddingLeft: 4,
        color: colors[q] || "var(--muted)",
        fontFamily: "var(--font-mono)",
      }}
    >
      {qualityLabel(q, lang)}
    </span>
  );
}
