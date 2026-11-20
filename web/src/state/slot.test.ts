import { describe, expect, it } from "vitest";
import { FIXED_SLOTS, isValidSlot, snapSlot } from "./slot";

describe("fixed slots", () => {
  it("accepts only FIXED_SLOTS", () => {
    for (const s of FIXED_SLOTS) expect(isValidSlot(s)).toBe(true);
    expect(isValidSlot("13:04")).toBe(false);
    expect(isValidSlot("09:29")).toBe(false);
    expect(isValidSlot("14:26")).toBe(false);
  });

  it("snaps 13:04 → 13:30", () => {
    expect(snapSlot("13:04")).toBe("13:30");
  });

  it("snaps to nearest bounds", () => {
    expect(snapSlot("09:40")).toBe("09:30");
    expect(snapSlot("10:00")).toBe("10:30");
    expect(snapSlot("11:00")).toBe("11:25");
    expect(snapSlot("14:20")).toBe("14:25");
    expect(snapSlot("13:30")).toBe("13:30");
  });
});
