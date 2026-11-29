import { useSyncExternalStore } from "react";
import { t } from "../i18n";
import type { Lang } from "../state/prefs";
import { currentLimitNotice, subscribeLimitNotice } from "../state/limitNotice";

/** Fixed-position notice for 429 / busy responses, in the current language. */
export function LimitNotice({ lang }: { lang: Lang }) {
  const notice = useSyncExternalStore(subscribeLimitNotice, currentLimitNotice, () => null);
  if (!notice) return null;
  return (
    <div className="uc-limit-notice" role="status" aria-live="polite" data-testid="limit-notice">
      {t(lang, `limit.${notice.code}`)}
    </div>
  );
}
