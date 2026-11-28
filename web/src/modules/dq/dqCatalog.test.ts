import { describe, expect, it } from "vitest";
import { DQ_CODES, dqIssueSentence } from "./dqCatalog";

const CODE_TOKEN = /\b[A-Z_]{3,}\b/;

// Backend completeness is checked by tests/unit/test_dq_catalog_complete.py.
describe("DQ issue labels", () => {
  it.each(DQ_CODES)("%s has a Vietnamese and an English label without a raw code", (code) => {
    for (const lang of ["vi", "en"] as const) {
      const text = dqIssueSentence(lang, code, 3);
      expect(text).not.toMatch(CODE_TOKEN);
      expect(text).not.toBe(dqIssueSentence(lang, "SOMETHING_UNMAPPED", 3));
    }
  });

  it("never echoes an unmapped code", () => {
    expect(dqIssueSentence("vi", "BRAND_NEW_CODE", 2)).toBe("Sự cố chưa phân loại — 2");
    expect(dqIssueSentence("en", "BRAND_NEW_CODE", 2)).toBe("Unclassified issue — 2");
  });
});
