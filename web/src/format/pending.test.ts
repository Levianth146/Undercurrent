import { describe, expect, it } from "vitest";
import { whenLoaded } from "./pending";

describe("whenLoaded", () => {
  it("reads as loading while the request is in flight, whatever the fallback text", () => {
    expect(whenLoaded("vi", true, "—")).toBe("Đang tải…");
    expect(whenLoaded("en", true, "0")).toBe("Loading…");
  });

  it("keeps the completed value, including an empty one", () => {
    expect(whenLoaded("vi", false, "—")).toBe("—");
    expect(whenLoaded("vi", false, "0")).toBe("0");
  });
});
