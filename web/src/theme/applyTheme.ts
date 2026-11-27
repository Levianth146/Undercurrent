export type ThemeId = "classic" | "desk";

export function applyTheme(theme: ThemeId): void {
  const root = document.documentElement;
  root.setAttribute("data-theme", theme);
  const bg = getComputedStyle(root).getPropertyValue("--panel").trim();
  if (bg) document.querySelector('meta[name="theme-color"]')?.setAttribute("content", bg);
}
