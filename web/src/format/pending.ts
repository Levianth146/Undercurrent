import { t } from "../i18n";
import type { Lang } from "../state/prefs";

/**
 * A request in flight is not missing data: show "loading" instead of the placeholder the
 * formatters return. "—" and "no data" are only for a completed, empty response.
 */
export function whenLoaded(lang: Lang, pending: boolean, text: string): string {
  return pending ? t(lang, "state.loading") : text;
}
