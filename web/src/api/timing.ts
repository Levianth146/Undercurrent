/** Dev per-request timing + last RTT for the status bar. */

let lastRttMs = 0;
const listeners = new Set<(ms: number) => void>();

export function getLastRttMs(): number {
  return lastRttMs;
}

export function subscribeRtt(fn: (ms: number) => void): () => void {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export function noteRequestTiming(path: string, rttMs: number): void {
  lastRttMs = rttMs;
  for (const fn of listeners) fn(rttMs);
  if (import.meta.env.DEV) {
    // eslint-disable-next-line no-console
    console.debug(`[api] ${Math.round(rttMs)} ms ${path}`);
  }
}
