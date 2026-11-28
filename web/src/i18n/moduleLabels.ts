/**
 * Console names of the versioned engine modules (MODULE_LOGIC_* refs from the API).
 * Every view that prints a module name uses this map; completeness is checked by
 * tests/unit/test_module_label_catalog_complete.py.
 */
import type { Lang } from "../state/prefs";

const VI: Record<string, string> = {
  bars: "Dựng thanh giá",
  A: "Dòng ngoại (A)",
  B: "Toàn vẹn sổ lệnh (B)",
  sim: "Khớp lệnh mô phỏng",
};

const EN: Record<string, string> = {
  bars: "Bar builder",
  A: "Foreign flow (A)",
  B: "Book integrity (B)",
  sim: "Simulated execution",
};

/** Label of one module ref; an unknown ref is returned unchanged. */
export function moduleLabel(lang: Lang, ref: string): string {
  return (lang === "vi" ? VI : EN)[ref] ?? ref;
}
