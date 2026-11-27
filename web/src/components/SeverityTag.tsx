import { alertTypeLabel, severityLabel } from "../i18n/labels";
import type { Lang } from "../state/prefs";

export type SeverityKind = "severity" | "class" | "alert";
export type SeverityTone = "info" | "notice" | "warn" | "reject" | "stale";

/** One scale — Thông tin (info) · Chú ý (notice) · Cảnh báo (warn) · Từ chối (reject).
 * "WARN" is "Chú ý" on alerts and "Cảnh báo" on gate checks, matching severityLabel. */
export function severityTone(
  raw: string | null | undefined,
  kind: SeverityKind = "severity",
): SeverityTone {
  const u = (raw || "").toUpperCase();
  if (u.includes("STALE")) return "stale";
  if (u.includes("REJECT")) return "reject";
  if (u === "ALERT" || u === "HIGH") return "warn";
  if (u === "PULL" || u.includes("TRAP") || u.startsWith("STEALTH")) return "warn";
  if (u === "WALL" || u === "SWEEP" || u === "REPRICE") return "notice";
  if (u.includes("WARN") || u.includes("DEGRADED")) {
    return kind === "alert" ? "notice" : "warn";
  }
  return "info";
}

export function SeverityTag({
  lang,
  value,
  kind = "severity",
}: {
  lang: Lang;
  value?: string | null;
  kind?: SeverityKind;
}) {
  const label =
    kind === "class"
      ? alertTypeLabel(lang, value)
      : severityLabel(lang, value, kind === "alert" ? "alert" : "gate");
  return <span className={`uc-severity-tag ${severityTone(value, kind)}`}>{label}</span>;
}
