import vi from "./vi.json";
import en from "./en.json";
import type { Lang } from "../state/prefs";

const catalogs: Record<Lang, Record<string, string>> = { vi, en };

export function t(lang: Lang, key: string): string {
  return catalogs[lang][key] ?? catalogs.vi[key] ?? key;
}

export function catalogKeys(lang: Lang): string[] {
  return Object.keys(catalogs[lang]).sort();
}
