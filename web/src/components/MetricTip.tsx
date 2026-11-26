import { t } from "../i18n";
import type { Lang } from "../state/prefs";

/** Info glyph with metric tooltip (definition / threshold / source). */
export function MetricTip({
  lang,
  tipKey,
  title,
}: {
  lang: Lang;
  tipKey: string;
  title?: string;
}) {
  const tipText = title ?? t(lang, tipKey);
  return (
    <span
      title={tipText}
      style={{
        marginLeft: 4,
        color: "var(--muted)",
        cursor: "help",
        fontFamily: "var(--font-ui)",
        fontSize: 11,
        lineHeight: 1,
      }}
      aria-label={tipText}
    >
      ⓘ
    </span>
  );
}
