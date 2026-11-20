import { t } from "../i18n";
import type { Lang } from "../state/prefs";

/** Info glyph with metric tooltip (definition / threshold / source). */
export function MetricTip({ lang, tipKey }: { lang: Lang; tipKey: string }) {
  return (
    <span
      title={t(lang, tipKey)}
      style={{
        marginLeft: 4,
        color: "var(--muted)",
        cursor: "help",
        fontFamily: "var(--font-ui)",
        fontSize: 11,
        lineHeight: 1,
      }}
      aria-label={t(lang, tipKey)}
    >
      ⓘ
    </span>
  );
}
