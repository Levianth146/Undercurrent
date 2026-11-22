import { t } from "../i18n";
import type { Lang } from "../state/prefs";
import type { ThemeId } from "../theme/applyTheme";
import { applyTheme } from "../theme/applyTheme";

export function MenuBar({
  lang,
  theme,
  onLang,
  onTheme,
  onRefresh,
}: {
  lang: Lang;
  theme: ThemeId;
  onLang: (l: Lang) => void;
  onTheme: (t: ThemeId) => void;
  onRefresh: () => void;
}) {
  return (
    <header
      style={{
        height: 24,
        flex: "0 0 24px",
        display: "flex",
        alignItems: "center",
        gap: 12,
        padding: "0 8px",
        borderBottom: "1px solid var(--grid)",
        background: "var(--panel)",
      }}
      data-testid="menu-bar"
    >
      <strong>{t(lang, "app.title")}</strong>
      <span style={{ color: "var(--muted)" }}>{t(lang, "menu.session")}</span>
      <span style={{ color: "var(--muted)" }}>{t(lang, "menu.market")}</span>
      <span style={{ color: "var(--muted)" }}>{t(lang, "menu.trade")}</span>
      <span style={{ color: "var(--muted)" }}>{t(lang, "menu.risk")}</span>
      <span style={{ color: "var(--muted)" }}>{t(lang, "menu.report")}</span>
      <span style={{ flex: 1 }} />
      <button type="button" onClick={onRefresh} data-testid="menu-refresh">
        {t(lang, "menu.refresh")}
      </button>
      <label>
        {t(lang, "menu.theme")}{" "}
        <select
          value={theme}
          onChange={(e) => {
            const th = e.target.value as ThemeId;
            applyTheme(th);
            onTheme(th);
          }}
          aria-label={t(lang, "menu.theme")}
          data-testid="theme-select"
        >
          <option value="classic">{t(lang, "theme.classic")}</option>
          <option value="desk">{t(lang, "theme.desk")}</option>
        </select>
      </label>
      <label>
        {t(lang, "menu.lang")}{" "}
        <select
          value={lang}
          onChange={(e) => onLang(e.target.value as Lang)}
          aria-label={t(lang, "menu.lang")}
          data-testid="lang-select"
        >
          <option value="vi">{t(lang, "lang.vi")}</option>
          <option value="en">{t(lang, "lang.en")}</option>
        </select>
      </label>
    </header>
  );
}
