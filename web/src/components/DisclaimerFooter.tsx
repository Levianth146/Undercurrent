import { t } from "../i18n";
import type { Lang } from "../state/prefs";

export function DisclaimerFooter({ lang }: { lang: Lang }) {
  return (
    <footer style={{ color: "var(--muted)", padding: "4px 8px", borderTop: "1px solid var(--grid)" }}>
      {t(lang, "disclaimer.footer")}
    </footer>
  );
}
