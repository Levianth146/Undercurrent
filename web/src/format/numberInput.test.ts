import { describe, expect, it } from "vitest";
import {
  deriveNotional,
  deriveQty,
  formatDecimalInput,
  groupDigits,
  parseDecimalInput,
  parseIntInput,
} from "./numberInput";

describe("integer inputs", () => {
  it("groups digits while typing (vi dots, en commas)", () => {
    expect(groupDigits("10000000000", "vi")).toBe("10.000.000.000");
    expect(groupDigits("10.000.0000", "vi")).toBe("100.000.000");
    expect(groupDigits("41600", "en")).toBe("41,600");
    expect(groupDigits("", "vi")).toBe("");
  });

  it("parses grouped text back to a number", () => {
    expect(parseIntInput("10.000.000.000")).toBe(10_000_000_000);
    expect(parseIntInput("41,600")).toBe(41_600);
    expect(parseIntInput("")).toBeNull();
  });
});

describe("decimal inputs", () => {
  it("uses comma decimals in vi and dot decimals in en", () => {
    expect(parseDecimalInput("0,10", "vi")).toBe(0.1);
    expect(parseDecimalInput("0.15", "en")).toBe(0.15);
    expect(parseDecimalInput("abc", "vi")).toBeNull();
    expect(formatDecimalInput(0.1, "vi")).toBe("0,10");
    expect(formatDecimalInput(0.15, "en")).toBe("0.15");
  });
});

describe("derived order size (FORMULAS §C1)", () => {
  it("floors notional / price to the 100-share lot", () => {
    expect(deriveQty(10_000_000_000, 240_500)).toBe(41_500);
    expect(deriveQty(10_000_000_000, 0)).toBeNull();
  });

  it("multiplies quantity by the reference price", () => {
    expect(deriveNotional(41_600, 240_000)).toBe(9_984_000_000);
    expect(deriveNotional(41_600, null)).toBeNull();
  });
});
