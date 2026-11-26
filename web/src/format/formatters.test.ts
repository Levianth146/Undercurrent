import { describe, expect, it } from "vitest";
import { formatMeasured, formatThreshold } from "./checkValue";
import { formatPct } from "./pct";
import { formatPrice } from "./price";
import { formatQty } from "./qty";
import { formatVnd } from "./vnd";

describe("locale formatters", () => {
  it("formats prices and qty with vi/en separators", () => {
    expect(formatPrice(248100, "vi")).toBe("248.100");
    expect(formatPrice(248100, "en")).toBe("248,100");
    expect(formatQty(50300, "vi")).toBe("50.300");
    expect(formatQty(50300, "en")).toBe("50,300");
    expect(formatVnd(10_000_000_000, "vi")).toBe("10,0 tỷ");
    expect(formatVnd(10_000_000_000, "en")).toBe("10.0 bn");
    expect(formatVnd(4_354_800_000_000, "vi")).toBe("4.354,8 tỷ");
    expect(formatVnd(1_204_334, "vi")).toBe("1.204.334");
  });

  it("formats pct_vis fraction ×100", () => {
    expect(formatPct(0.1861, "vi", { asFraction: true })).toMatch(/18[,.]61%/);
    expect(formatPct(0.1861, "en", { asFraction: true })).toBe("18.61%");
  });

  it("formats check measured/threshold without raw tokens", () => {
    expect(formatMeasured("SELF_CROSS", false, "vi")).toBe("Không");
    expect(formatMeasured("SELF_CROSS", true, "en")).toBe("Yes");
    expect(formatThreshold("DATA_QUALITY", "none allowed", "vi")).toBe("không cho phép");
    expect(formatMeasured("ORDER_NOTIONAL_MAX", 10_000_000_000, "vi")).toBe("10,0 tỷ");
    expect(formatThreshold("ORDER_NOTIONAL_MAX", { warn: 5e9, reject: 2e10 }, "vi")).toContain(
      "5,0 tỷ",
    );
    expect(formatThreshold("POST_TRADE_WEIGHT", { warn: 0.2, reject: 0.3 }, "vi")).toMatch(
      /20[,.]00%/,
    );
    expect(formatMeasured("POST_TRADE_WEIGHT", 0.2119, "vi")).toMatch(/21[,.]19%/);
  });
});

/** Scan formatted grid cell strings for bare integers ≥ 1000 (no separators). */
export function findUnformattedLargeInts(texts: string[]): string[] {
  const bad: string[] = [];
  const re = /(^|[^\d.,])(\d{4,})(?=[^\d.,]|$)/g;
  for (const text of texts) {
    let m: RegExpExecArray | null;
    while ((m = re.exec(text)) !== null) {
      const n = Number(m[2]);
      if (n >= 1900 && n <= 2100) continue; // year-like
      if (n >= 1000) bad.push(m[2]);
    }
  }
  return [...new Set(bad)];
}

describe("unformatted ≥1000 scanner", () => {
  it("flags bare thousands and accepts locale-formatted", () => {
    expect(findUnformattedLargeInts(["248100", "50.300", "248,100"])).toContain("248100");
    expect(findUnformattedLargeInts(["248.100", "50.300"])).toEqual([]);
    expect(findUnformattedLargeInts(["248,100", "50,300"])).toEqual([]);
  });

  it("scans rendered pretrade-style cells", () => {
    const cells = [
      formatPrice(248100, "vi"),
      formatQty(50300, "vi"),
      formatVnd(10_000_000_000, "vi"),
      formatMeasured("POST_TRADE_WEIGHT", 0.2119, "vi"),
      formatThreshold("ORDER_NOTIONAL_MAX", { warn: 5e9, reject: 2e10 }, "vi"),
    ];
    expect(findUnformattedLargeInts(cells)).toEqual([]);
  });
});
