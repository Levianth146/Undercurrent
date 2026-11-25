/**
 * F010 — Sentry for the React console.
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
] as const;

const denyKey = new RegExp(DENY.join("|"), "i");
const denyAssign = new RegExp(
  `\\b(?:${DENY.join("|")})\\s*=\\s*([^\\s&;"']+)`,
  "i",
);

function stripQuery(url: string): string {
  const i = url.indexOf("?");
  return i >= 0 ? url.slice(0, i) : url;
}

function scrubString(s: string): string {
  let out = s.replace(/(authorization\s*[:=]\s*)(bearer\s+)?\S+/gi, "$1$2<REDACTED>");
  out = out.replace(denyAssign, (m) => `${m.split("=")[0]}=<REDACTED>`);
  return out;
}

function scrubUnknown(key: string | null, value: unknown): unknown {
  if (key && denyKey.test(key)) return "<REDACTED>";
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

/** Call once before React render. Safe no-op when DSN empty / CI. */
export function initWebSentry(): void {
  const dsn = (import.meta.env.VITE_SENTRY_DSN_WEB as string | undefined)?.trim() || "";
  if (!dsn) return;
  // Vitest / Playwright / CI: never send even if a DSN leaked into the env.
  if (import.meta.env.MODE === "test") return;
  if ((import.meta.env.VITE_CI as string | undefined) === "1") return;

  const environment =
    ((import.meta.env.VITE_SENTRY_ENVIRONMENT as string | undefined) || "dev").trim() ===
    "ec2"
      ? "ec2"
      : "dev";

  Sentry.init({
    dsn,
    environment,
    release: (import.meta.env.VITE_GIT_SHA as string | undefined) || undefined,
    sendDefaultPii: false,
    // No Session Replay. If ever enabled: maskAllText / maskAllInputs required.
    integrations: [],
    beforeSend(event) {
      return scrubEvent(event) as typeof event;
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
