import { describe, expect, it } from "vitest";
import { filterSymbols, type SymbolRow } from "./SymbolCombobox";

const ROWS: SymbolRow[] = ["ACB", "HPG", "VIB", "VIC", "VNM", "VPB"].map((symbol) => ({
  symbol,
  exchange: "HOSE",
  name: null,
}));

describe("filterSymbols", () => {
  it("lists prefix matches before substring matches", () => {
    expect(filterSymbols(ROWS, "v").map((r) => r.symbol)).toEqual(["VIB", "VIC", "VNM", "VPB"]);
    expect(filterSymbols(ROWS, "b").map((r) => r.symbol)).toEqual(["ACB", "VIB", "VPB"]);
  });

  it("is case-insensitive and returns everything for an empty query", () => {
    expect(filterSymbols(ROWS, "vic").map((r) => r.symbol)).toEqual(["VIC"]);
    expect(filterSymbols(ROWS, "  ")).toHaveLength(ROWS.length);
  });

  it("returns nothing for a symbol outside the universe", () => {
    expect(filterSymbols(ROWS, "XYZ")).toEqual([]);
  });
});
