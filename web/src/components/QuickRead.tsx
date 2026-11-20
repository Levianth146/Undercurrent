import { t } from "../i18n";
import type { Lang } from "../state/prefs";

export type QuickReadPayload = { vi?: string; en?: string } | string | null | undefined;

export function QuickRead({
  lang,
  payload,
}: {
  lang: Lang;
  payload: QuickReadPayload;
}) {
  if (!payload) return null;
  const text =
    typeof payload === "string"
      ? payload
      : lang === "en"
        ? payload.en || payload.vi
        : payload.vi || payload.en;
  if (!text) return null;
  const caveat = /Lưu ý:|Note:/.test(text);
  return (
    <div className="uc-quick-read" data-testid="quick-read">
      <strong>{t(lang, "quickRead.title")}</strong>
      <span className={caveat ? "uc-caveat" : undefined}>{text}</span>
    </div>
  );
}
