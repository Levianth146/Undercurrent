import { alertTypeLabel, severityLabel } from "../i18n/labels";
import type { Lang } from "../state/prefs";

function toneFor(raw: string | null | undefined): string {
  const u = (raw || "").toUpperCase();
  if (
    u.includes("REJECT") ||
    u.includes("ALERT") ||
    u.includes("STEALTH_DISTRIBUTION") ||
    u === "PULL" ||
    u.includes("TRAP")
  ) {
    return "alert";
  }
  if (
    u.includes("WARN") ||
    u.includes("DEGRADED") ||
    u.includes("STEALTH_ACCUMULATION") ||
    u === "WALL" ||
    u === "SWEEP" ||
    u === "REPRICE"
  ) {
    return "warn";
  }
  if (u.includes("STALE")) return "stale";
  return "info";
}

export function SeverityTag({
  lang,
  value,
  kind = "severity",
}: {
  lang: Lang;
  value?: string | null;
  kind?: "severity" | "class" | "alert";
}) {
  const label =
    kind === "class"
      ? alertTypeLabel(lang, value)
      : severityLabel(lang, value, kind === "alert" ? "alert" : "gate");
  return <span className={`uc-severity-tag ${toneFor(value)}`}>{label}</span>;
}
