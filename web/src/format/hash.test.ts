import { describe, expect, it } from "vitest";
import { shortHash } from "./hash";

describe("shortHash", () => {
  it("drops the algorithm prefix and keeps 10 characters", () => {
    expect(shortHash("sha256:0743f9ab12cd34ef")).toBe("0743f9ab12");
    expect(shortHash("01676cf362e25e00")).toBe("01676cf362");
    expect(shortHash("v5")).toBe("v5");
  });
});
