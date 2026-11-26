/** CI: vi UI copy must not leak English/raw denylist tokens (r19a11/a12). */

import { describe, expect, it } from "vitest";
import vi from "./vi.json";

const DENY =
  /\b(?:PULL|REPRICE|BID|ASK|FILLED|CANCELLED|BUY|SELL|warmup|DEGRADED|qty|pretrade|blotter|fills|impact|Wall|placed|INFO|WARN|ALERT|REJECT|PASS|no_trade|ROOM_TIGHT|Heatmap|REPLAY|LIVE|TCA|seed|Bias|coverage|Front|Back|Risk|Ops|Slot|cfg|Ingest|batch|Module|Classic|Desk|Engine|Pipeline|Stage|Fingerprint|Lock|Hash|feed|token|net|baseline|bronze|silver|demo|radar|ticks?|bars?)\b/i;
const UNDERSCORE_WORD = /\b[A-Za-z]+_[A-Za-z0-9_]+\b/;

describe("vi i18n denylist", () => {
  it("no denylist tokens in vi.json values", () => {
    const hits: string[] = [];
    for (const [k, v] of Object.entries(vi as Record<string, string>)) {
      const scrubbed = String(v).replace(/\{[a-zA-Z0-9_]+\}/g, "");
      if (DENY.test(scrubbed) || UNDERSCORE_WORD.test(scrubbed)) {
        hits.push(`${k}: ${v}`);
      }
    }
    expect(hits, hits.join("\n")).toEqual([]);
  });
});
