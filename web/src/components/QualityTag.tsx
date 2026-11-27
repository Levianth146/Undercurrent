import type { Quality } from "../api/types";

const colors: Record<string, string> = {
  OK: "var(--muted)",
  DEGRADED: "var(--lv-notice)",
  STALE: "var(--stale)",
  NO_DATA: "var(--lv-reject)",
  FAILED: "var(--lv-reject)",
  PENDING_RERUN: "var(--accent)",
};

/** Human label for envelope quality (never show raw DEGRADED / underscores in vi). */
export function qualityLabel(quality: string, lang: "vi" | "en" = "vi"): string {
  const u = String(quality || "").toUpperCase();
  if (lang === "en") {
    if (u === "PENDING_RERUN") return "needs re-run";
    if (u === "DEGRADED") return "degraded";
    if (u === "NO_DATA") return "no data";
    return quality;
  }
  if (u === "PENDING_RERUN") return "cần chạy lại";
  if (u === "DEGRADED") return "chất lượng suy giảm";
  if (u === "STALE") return "dữ liệu cũ";
  if (u === "NO_DATA") return "không có dữ liệu";
  if (u === "FAILED") return "lỗi";
  if (u === "OK") return "OK";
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
    return <span style={{ color: "var(--muted)", fontFamily: "var(--font-num)" }}>—</span>;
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
        fontFamily: "var(--font-num)",
      }}
    >
      {qualityLabel(q, lang)}
    </span>
  );
}
