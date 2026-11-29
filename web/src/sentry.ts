/**
 * F010/F010b — Sentry for the React console.
 * Empty VITE_SENTRY_DSN_WEB → disabled. No Session Replay.
 */
import * as Sentry from "@sentry/react";

const DENY = [
  "token",
  "access_token",
  "refresh_token",
  "consumer_id",
  "consumer_secret",
  "private_key",
  "otp",
  "password",
  "account",
  "account_no",
  "pin",
  "authorization",
  "x-api-key",
  "uc_api_key",
  "api_key",
  "api_secret",
] as const;

const DENY_NORM = new Set(DENY.map((k) => k.toLowerCase().replace(/-/g, "_")));

function normKey(key: string): string {
  return key.toLowerCase().replace(/-/g, "_");
}

function keyDenied(key: string | null | undefined): boolean {
  if (!key) return false;
  return DENY_NORM.has(normKey(key));
}

const denyAssign = new RegExp(
  `\\b(?:${DENY.join("|")})\\s*=\\s*([^\\s&;"']+)`,
  "gi",
);
const denyJson = new RegExp(
  `(["'])(${DENY.join("|")})\\1\\s*:\\s*(["'])(.*?)\\3`,
  "gi",
);
const urlRe = /(?:https?|wss?):\/\/[^\s"'<>]+/gi;

function stripQuery(url: string): string {
  const i = url.indexOf("?");
  return i >= 0 ? url.slice(0, i) : url;
}

/** Exported for unit tests. */
export function scrubString(s: string): string {
  let out = s.replace(/(authorization\s*[:=]\s*)(bearer\s+)?\S+/gi, "$1$2<REDACTED>");
  out = out.replace(denyAssign, (m) => `${m.split("=")[0]}=<REDACTED>`);
  out = out.replace(denyJson, (_m, q1, key, q2) => `${q1}${key}${q1}: ${q2}<REDACTED>${q2}`);
  if (out.includes("://") && out.includes("?")) {
    out = out.replace(urlRe, (u) => stripQuery(u));
  }
  return out;
}

function scrubUnknown(key: string | null, value: unknown): unknown {
  if (keyDenied(key)) return "<REDACTED>";
  if (value && typeof value === "object" && !Array.isArray(value)) {
    const o = value as Record<string, unknown>;
    const next: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(o)) next[k] = scrubUnknown(k, v);
    return next;
  }
  if (Array.isArray(value)) return value.map((v) => scrubUnknown(key, v));
  if (typeof value === "string") return scrubString(value);
  return value;
}

function scrubEvent(event: Sentry.Event): Sentry.Event {
  const scrubbed = scrubUnknown(null, event) as Sentry.Event;
  if (scrubbed.request?.url) {
    scrubbed.request.url = stripQuery(scrubbed.request.url);
  }
  if (scrubbed.request && "query_string" in scrubbed.request) {
    (scrubbed.request as { query_string?: string }).query_string = "<REDACTED>";
  }
  return scrubbed;
}

/** VITE_SENTRY_ENVIRONMENT, or "dev" when unset or not a plain name. */
export function sentryEnvironment(raw: string | undefined): string {
  const name = (raw || "").trim();
  return /^[A-Za-z0-9_-]{1,32}$/.test(name) ? name : "dev";
}

/** Call once before React render. Safe no-op when DSN empty / CI. */
export function initWebSentry(): void {
  const dsn = (import.meta.env.VITE_SENTRY_DSN_WEB as string | undefined)?.trim() || "";
  if (!dsn) return;
  if (import.meta.env.MODE === "test") return;
  if ((import.meta.env.VITE_CI as string | undefined) === "1") return;

  const environment = sentryEnvironment(
    import.meta.env.VITE_SENTRY_ENVIRONMENT as string | undefined,
  );

  Sentry.init({
    dsn,
    environment,
    release: (import.meta.env.VITE_GIT_SHA as string | undefined) || undefined,
    sendDefaultPii: false,
    // No Session Replay. If ever enabled: maskAllText / maskAllInputs required.
    integrations: [],
    beforeSend(event) {
      const scrubbed = scrubEvent(event) as typeof event;
      // Do not let Sentry infer geo from client IP.
      scrubbed.user = { ...(scrubbed.user || {}), ip_address: null };
      return scrubbed;
    },
    beforeBreadcrumb(crumb) {
      if (crumb.data && typeof crumb.data === "object") {
        const data = { ...(crumb.data as Record<string, unknown>) };
        if (typeof data.url === "string") data.url = stripQuery(data.url);
        crumb.data = scrubUnknown(null, data) as Record<string, unknown>;
      }
      if (typeof crumb.message === "string") crumb.message = scrubString(crumb.message);
      return crumb;
    },
  });
}
