import { describe, expect, it } from "vitest";
import viMd from "../../../content/method.vi.md?raw";
import enMd from "../../../content/method.en.md?raw";
import { METHOD_HIGHLIGHTS } from "./methodHighlights";

/** Data facts belong to the API; the method text explains the method only. */
const DATA_FACTS: [string, RegExp][] = [
  ["calendar date", /\b20\d\d-\d\d-\d\d\b|\b\d{1,2}\/(?:0?[1-9]|1[0-2])(?:\/20\d\d)?\b|\b\d{1,2} (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\b/],
  ["session count", /\b\d+\s*(?:phiên giao dịch|trading sessions)/i],
  ["frames per day", /\d[\d.,–\s]*\s*(?:triệu khung|million frames|M frames)/i],
  ["symbol count", /\b\d+\s*(?:mã\*\*|symbols\b)/i],
  ["example ticker", /\b(?:VPB|VHM|FPT|VIC|VNM|HPG|ACB|MBB|TCB)\b/],
  ["example order", /(?:order|lệnh)\s*#?42\b/i],
];

const rail = METHOD_HIGHLIGHTS.flatMap((h) => h.bullets.flatMap((b) => [b.vi, b.en])).join("\n");

describe("method page text has no hard-coded data facts", () => {
  it.each([
    ["method.vi.md", viMd],
    ["method.en.md", enMd],
    ["highlight rail", rail],
  ])("%s", (_name, text) => {
    const found = DATA_FACTS.flatMap(([kind, re]) => {
      const hit = text.split("\n").find((line) => re.test(line));
      return hit ? [`${kind}: ${hit.trim()}`] : [];
    });
    expect(found).toEqual([]);
  });

  it("marks where the API facts go in both languages", () => {
    for (const md of [viMd, enMd]) expect(md).toContain("<!-- data-facts -->");
  });
});
