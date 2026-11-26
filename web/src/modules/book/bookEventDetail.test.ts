import { describe, expect, it } from "vitest";
import { bookEventDetailLine } from "./bookEventDetail";

describe("bookEventDetailLine REPRICE", () => {
  it("ASK → dời N cp xuống P", () => {
    const line = bookEventDetailLine("vi", {
      kind: "REPRICE",
      side: "ASK",
      details: { moved_qty: 18200, new_price: 47400 },
    });
    expect(line).toMatch(/dời .+ cp xuống/);
    expect(line).toContain("47.400");
  });

  it("BID → dời N cp lên P", () => {
    const line = bookEventDetailLine("vi", {
      kind: "REPRICE",
      side: "BID",
      details: { moved_qty: 18200, new_price: 47400 },
    });
    expect(line).toMatch(/dời .+ cp lên/);
    expect(line).toContain("18.200");
  });
});
