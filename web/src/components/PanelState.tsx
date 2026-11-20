import { t } from "../i18n";
import type { Lang } from "../state/prefs";

export function PanelState({
  lang,
  kind,
  detail,
}: {
  lang: Lang;
  kind: "loading" | "noData" | "error";
  detail?: string;
}) {
  const msg =
    kind === "loading"
      ? t(lang, "state.loading")
      : kind === "noData"
        ? t(lang, "state.noData")
        : `${t(lang, "state.error")}${detail ? `: ${detail}` : ""}`;
  return <div style={{ padding: 8, color: "var(--muted)" }}>{msg}</div>;
}
