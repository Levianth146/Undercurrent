/** Translate foreign quality / warmup flags for grid + tooltip. */

import { t } from "../../i18n";
import type { Lang } from "../../state/prefs";

function canonFlag(raw: string): string {
  const key = String(raw || "").trim();
  const upper = key.toUpperCase();
  if (key === "warmup" || upper === "WARMUP" || upper === "WARMUP_SAME_SESSION") {
    return "warmup";
  }
  if (upper === "ROOM_TIGHT") return "ROOM_TIGHT";
  if (upper === "NO_SIGMA") return "NO_SIGMA";
  if (upper === "DEGRADED") return "DEGRADED";
  if (upper === "STALE") return "STALE";
  return key;
}

export function flagLabel(lang: Lang, raw: string): { label: string; tip: string } {
  const canon = canonFlag(raw);
  const known = ["warmup", "ROOM_TIGHT", "NO_SIGMA", "DEGRADED", "STALE"];
  if (known.includes(canon)) {
    const i18nKey = `flag.${canon}`;
    return { label: t(lang, i18nKey), tip: t(lang, `${i18nKey}.tip`) };
  }
  return { label: canon || "—", tip: canon || "" };
}
