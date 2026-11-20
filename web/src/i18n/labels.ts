import { t } from "./index";
import type { Lang } from "../state/prefs";

const CLASS_KEYS: Record<string, string> = {
  STEALTH_ACCUMULATION: "class.STEALTH_ACCUMULATION",
  STEALTH_DISTRIBUTION: "class.STEALTH_DISTRIBUTION",
  AGGRESSIVE_ACCUMULATION: "class.AGGRESSIVE_ACCUMULATION",
  AGGRESSIVE_DISTRIBUTION: "class.AGGRESSIVE_DISTRIBUTION",
};

export function classLabel(lang: Lang, code: string | null | undefined): string {
  if (!code) return "—";
  const key = CLASS_KEYS[code];
  return key ? t(lang, key) : code;
}

export function stageLabel(lang: Lang, status: string | null | undefined): string {
  if (!status) return "—";
  const map: Record<string, string> = {
    ok: "stage.ok",
    missing: "stage.missing",
    dirty: "stage.dirty",
    running: "stage.running",
    failed: "stage.failed",
  };
  const key = map[String(status).toLowerCase()];
  return key ? t(lang, key) : String(status);
}

export function severityLabel(lang: Lang, sev: string | null | undefined): string {
  if (!sev) return "—";
  const key = `sev.${String(sev).toUpperCase()}`;
  const v = t(lang, key);
  return v === key ? String(sev) : v;
}

export function reasonLabel(lang: Lang, checkName: string | null | undefined): string {
  if (!checkName) return "—";
  const key = `reason.${String(checkName).toUpperCase()}`;
  const v = t(lang, key);
  return v === key ? String(checkName).replaceAll("_", " ") : v;
}

export function alertTypeLabel(lang: Lang, code: string | null | undefined): string {
  if (!code) return "—";
  const upper = String(code).toUpperCase();
  if (upper.startsWith("STEALTH") || upper.startsWith("AGGRESSIVE")) {
    return classLabel(lang, upper);
  }
  const key = `alert.${upper}`;
  const v = t(lang, key);
  return v === key ? upper.replaceAll("_", " ") : v;
}

export function gridLocaleText(lang: Lang): Record<string, string> {
  return {
    noRowsToShow: t(lang, "grid.noRows"),
    loadingOoo: t(lang, "state.loading"),
  };
}
