import { afterEach, describe, expect, it, vi } from "vitest";
import { apiGet, apiPost, shouldRetry, ApiError } from "./client";
import { currentLimitNotice, limitKey, clearLimitNotice } from "../state/limitNotice";
import { t } from "../i18n";

function reply(status: number, body: unknown, headers: Record<string, string> = {}) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(JSON.stringify(body), { status, headers })),
  );
}

afterEach(() => {
  clearLimitNotice();
  vi.unstubAllGlobals();
});

describe("API limit responses", () => {
  it("raises a notice on 429 with the retry delay", async () => {
    reply(429, { detail: { error: "RATE_LIMITED" } }, { "Retry-After": "7" });
    const err = await apiGet("/sessions").catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(limitKey(err)).toBe("limit.RATE_LIMITED");
    expect(currentLimitNotice()).toEqual({ code: "RATE_LIMITED", retryAfterSec: 7 });
  });

  it("raises a notice on a busy compute queue", async () => {
    reply(503, { detail: { error: "COMPUTE_BUSY" } }, { "Retry-After": "5" });
    const err = await apiPost("/pretrade", {}).catch((e: unknown) => e);
    expect(limitKey(err)).toBe("limit.COMPUTE_BUSY");
    expect(currentLimitNotice()?.code).toBe("COMPUTE_BUSY");
  });

  it("treats a 429 without a JSON body (a proxy in front) as rate limited", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response("<html>", { status: 429 })));
    const err = await apiGet("/sessions").catch((e: unknown) => e);
    expect(limitKey(err)).toBe("limit.RATE_LIMITED");
  });

  it("leaves other failures alone", async () => {
    reply(503, { detail: "down" });
    const err = await apiGet("/sessions").catch((e: unknown) => e);
    expect(limitKey(err)).toBeNull();
    expect(currentLimitNotice()).toBeNull();
  });

  it("has vi and en text for every limit code", () => {
    for (const code of ["RATE_LIMITED", "COMPUTE_BUSY"]) {
      const key = `limit.${code}`;
      expect(t("vi", key)).not.toBe(key);
      expect(t("en", key)).not.toBe(key);
      expect(t("en", key)).not.toBe(t("vi", key));
    }
  });

  it("does not retry refusals, which would use up the limit", () => {
    for (const status of [403, 404, 429]) {
      expect(shouldRetry(0, new ApiError("x", status))).toBe(false);
    }
    expect(shouldRetry(0, new ApiError("x", 500))).toBe(true);
    expect(shouldRetry(1, new ApiError("x", 500))).toBe(false);
  });
});
