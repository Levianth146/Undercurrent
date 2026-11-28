import { describe, expect, it } from "vitest";
import { moduleLabel } from "./moduleLabels";

describe("moduleLabel", () => {
  it("names the bar builder in both languages", () => {
    expect(moduleLabel("vi", "bars")).toBe("Dựng thanh giá");
    expect(moduleLabel("en", "bars")).toBe("Bar builder");
  });

  it("names the analytics modules and the simulator", () => {
    expect(moduleLabel("vi", "A")).toBe("Dòng ngoại (A)");
    expect(moduleLabel("vi", "B")).toBe("Toàn vẹn sổ lệnh (B)");
    expect(moduleLabel("vi", "sim")).toBe("Khớp lệnh mô phỏng");
    expect(moduleLabel("en", "A")).toBe("Foreign flow (A)");
    expect(moduleLabel("en", "B")).toBe("Book integrity (B)");
    expect(moduleLabel("en", "sim")).toBe("Simulated execution");
  });

  it("falls back to the given name for an unknown module", () => {
    expect(moduleLabel("vi", "zz")).toBe("zz");
  });
});
