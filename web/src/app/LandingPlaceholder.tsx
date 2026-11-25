import { t } from "../i18n";
import type { Lang } from "../state/prefs";
import { navigate } from "./routing";

/** B2 landing reserved at "/"; B1 ships a placeholder only. */
export function LandingPlaceholder({ lang }: { lang: Lang }) {
  return (
    <div className="uc-landing" data-testid="landing-placeholder">
      <h1 translate="no">{t(lang, "app.title")}</h1>
      <p>{t(lang, "landing.placeholder")}</p>
      <button
        type="button"
        className="primary"
        data-testid="landing-enter-app"
        onClick={() => navigate("/app/front/overview")}
      >
        {t(lang, "landing.enter")}
      </button>
      <p className="uc-landing-disclaimer">{t(lang, "disclaimer.footer")}</p>
    </div>
  );
}
