import { applyTheme, type ThemeId } from "../theme/applyTheme";

export type Lang = "vi" | "en";

export type Prefs = { lang: Lang; theme: ThemeId };

const KEY = "uc.lang";
const THEME_KEY = "uc.theme";

export function loadPrefs(): Prefs {
  const lang = (localStorage.getItem(KEY) as Lang) || "vi";
  const theme = (localStorage.getItem(THEME_KEY) as ThemeId) || "desk";
  return {
    lang: lang === "en" ? "en" : "vi",
    theme: theme === "classic" ? "classic" : "desk",
  };
}

export function savePrefs(p: Prefs): void {
  localStorage.setItem(KEY, p.lang);
  localStorage.setItem(THEME_KEY, p.theme);
  applyTheme(p.theme);
  document.documentElement.lang = p.lang;
}
