import { describe, expect, it } from "vitest";
import { canSimSubmit } from "./submitGate";

describe("canSimSubmit", () => {
  it("allows PASS and WARN", () => {
    expect(canSimSubmit("PASS")).toBe(true);
    expect(canSimSubmit("WARN")).toBe(true);
  });
  it("blocks REJECT", () => {
    expect(canSimSubmit("REJECT")).toBe(false);
  });
});
