import type { Envelope } from "./types";
import { noteRequestTiming } from "./timing";

const base = (import.meta.env.VITE_API_BASE as string) || "/v1";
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

export async function apiGet<T>(path: string): Promise<{ body: Envelope<T>; rttMs: number }> {
  const t0 = performance.now();
  const headers: Record<string, string> = { Accept: "application/json" };
  if (key) headers["X-API-Key"] = key;
  const res = await fetch(`${base}${path}`, { headers });
  const rttMs = performance.now() - t0;
  noteRequestTiming(path, rttMs);
  const body = (await res.json()) as Envelope<T>;
  if (!res.ok) {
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
  const body = (await res.json()) as Envelope<T>;
  if (!res.ok) {
    throw new ApiError(`HTTP ${res.status}`, res.status, (body as { detail?: unknown }).detail ?? body);
  }
  return { body, rttMs };
}
