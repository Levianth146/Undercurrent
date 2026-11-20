import type { ReactNode } from "react";
import { t } from "../i18n";
import type { Lang } from "../state/prefs";

export type QuickReadPayload =
  | {
      vi?: string;
      en?: string;
      caveat_vi?: string;
      caveat_en?: string;
    }
  | string
  | null
  | undefined;

/** Render ⟨n⟩ markers as mono spans; plain text stays neutral. */
export function renderQuickParts(text: string): ReactNode[] {
  const parts = text.split(/(⟨[^⟩]*⟩)/g).filter((p) => p.length > 0);
  return parts.map((p, i) => {
    if (p.startsWith("⟨") && p.endsWith("⟩")) {
      return (
        <span key={i} className="uc-qr-num">
          {p.slice(1, -1)}
        </span>
      );
    }
    return <span key={i}>{p}</span>;
  });
}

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
  const caveat =
    typeof payload === "string"
      ? ""
      : lang === "en"
        ? payload.caveat_en || ""
        : payload.caveat_vi || "";
  // Legacy: caveat embedded as "Lưu ý:" / "Note:" in body
  const embedded = /(?:Lưu ý:|Note:)\s*.+$/.exec(text);
  let body = text;
  let cav = caveat;
  if (!cav && embedded) {
    body = text.slice(0, embedded.index).trimEnd();
    cav = embedded[0];
  }
  return (
    <div className="uc-quick-read" data-testid="quick-read">
      <strong>{t(lang, "quickRead.title")}</strong>
      <span className="uc-qr-body">{renderQuickParts(body)}</span>
      {cav ? <span className="uc-caveat">{renderQuickParts(cav)}</span> : null}
    </div>
  );
}
