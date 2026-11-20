import { describe, expect, it } from "vitest";
import { isValidSlot } from "./slot";

describe("isValidSlot", () => {
  it("accepts bounds", () => {
    expect(isValidSlot("09:30")).toBe(true);
    expect(isValidSlot("14:25")).toBe(true);
  });
  it("rejects outside", () => {
    expect(isValidSlot("09:29")).toBe(false);
    expect(isValidSlot("14:26")).toBe(false);
  });
});
