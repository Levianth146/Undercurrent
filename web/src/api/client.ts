import type { Envelope } from "./types";
import { noteRequestTiming } from "./timing";
import { limitCode, showLimitNotice } from "../state/limitNotice";

// Same origin locally; the Vercel build points this at the API host, e.g. https://host/v1.
const base = ((import.meta.env.VITE_API_BASE as string) || "/v1").replace(/\/+$/, "");
const key = (import.meta.env.VITE_UC_API_KEY as string) || "";

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
    public detail?: unknown,
  ) {
    super(message);
  }
}

/** A proxy in front of the API may refuse with an HTML body. */
async function readBody<T>(res: Response): Promise<Envelope<T>> {
  try {
    return (await res.json()) as Envelope<T>;
  } catch (e) {
    if (res.ok) throw e;
    return {} as Envelope<T>;
  }
}

function noteLimit(res: Response, body: unknown): void {
  const code = limitCode(res.status, body);
  if (!code) return;
  showLimitNotice({ code, retryAfterSec: Number(res.headers.get("Retry-After")) || 0 });
}

/** Retrying a refusal cannot succeed and spends the visitor's rate limit. */
export function shouldRetry(failureCount: number, error: unknown): boolean {
  if (error instanceof ApiError && [403, 404, 429].includes(error.status)) return false;
  return failureCount < 1;
}

export async function apiGet<T>(path: string): Promise<{ body: Envelope<T>; rttMs: number }> {
  const t0 = performance.now();
  const headers: Record<string, string> = { Accept: "application/json" };
  if (key) headers["X-API-Key"] = key;
  const res = await fetch(`${base}${path}`, { headers });
  const rttMs = performance.now() - t0;
  noteRequestTiming(path, rttMs);
  const body = await readBody<T>(res);
  if (!res.ok) {
    noteLimit(res, body);
    throw new ApiError(`HTTP ${res.status}`, res.status, body);
  }
  return { body, rttMs };
}

export async function apiPost<T>(
  path: string,
  payload: unknown,
): Promise<{ body: Envelope<T>; rttMs: number }> {
  const t0 = performance.now();
  const headers: Record<string, string> = {
    Accept: "application/json",
    "Content-Type": "application/json",
  };
  if (key) headers["X-API-Key"] = key;
  const res = await fetch(`${base}${path}`, {
    method: "POST",
    headers,
    body: JSON.stringify(payload),
  });
  const rttMs = performance.now() - t0;
  noteRequestTiming(path, rttMs);
  const body = await readBody<T>(res);
  if (!res.ok) {
    noteLimit(res, body);
    throw new ApiError(`HTTP ${res.status}`, res.status, (body as { detail?: unknown }).detail ?? body);
  }
  return { body, rttMs };
}
