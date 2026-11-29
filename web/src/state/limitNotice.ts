/** Latest rate-limit / busy refusal from the public API, shown as a notice. */
import { ApiError } from "../api/client";

export type LimitCode = "RATE_LIMITED" | "COMPUTE_BUSY";
export type LimitNotice = { code: LimitCode; retryAfterSec: number };

/** The notice stays at least this long so it can be read. */
const MIN_VISIBLE_SEC = 5;

let current: LimitNotice | null = null;
let timer: ReturnType<typeof setTimeout> | undefined;
const listeners = new Set<() => void>();

function set(next: LimitNotice | null): void {
  current = next;
  for (const l of listeners) l();
}

export function showLimitNotice(notice: LimitNotice): void {
  if (timer !== undefined) clearTimeout(timer);
  timer = setTimeout(clearLimitNotice, Math.max(notice.retryAfterSec, MIN_VISIBLE_SEC) * 1000);
  set(notice);
}

export function clearLimitNotice(): void {
  if (timer !== undefined) clearTimeout(timer);
  timer = undefined;
  set(null);
}

export function currentLimitNotice(): LimitNotice | null {
  return current;
}

export function subscribeLimitNotice(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function limitCode(status: number, body: unknown): LimitCode | null {
  const outer = (body as { detail?: unknown } | null | undefined)?.detail ?? body;
  const code = (outer as { error?: unknown } | null | undefined)?.error;
  if (status === 429) return "RATE_LIMITED";
  return status === 503 && code === "COMPUTE_BUSY" ? "COMPUTE_BUSY" : null;
}

/** i18n key for a limit refusal, or null for any other error. */
export function limitKey(error: unknown): string | null {
  if (!(error instanceof ApiError)) return null;
  const code = limitCode(error.status, error.detail);
  return code ? `limit.${code}` : null;
}
