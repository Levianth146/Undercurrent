import { describe, expect, it } from "vitest";
import { tidyPercent, tidySummary } from "./summaryText";

describe("batch summary wording", () => {
  it("writes percentages without a space", () => {
    expect(tidyPercent("≥25 % ADV")).toBe("≥25% ADV");
    expect(tidyPercent("0–1 % ADV · 47,7 %")).toBe("0–1% ADV · 47,7%");
  });

  it("capitalises the first word, including Vietnamese letters", () => {
    expect(tidySummary("tỷ lệ nằm trong dải 28%; nhóm ≥25 % ADV.")).toBe(
      "Tỷ lệ nằm trong dải 28%; nhóm ≥25% ADV.",
    );
    expect(tidySummary("độ lệch")).toBe("Độ lệch");
    expect(tidySummary("")).toBe("");
  });
});
