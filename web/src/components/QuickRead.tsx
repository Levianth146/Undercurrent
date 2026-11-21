import type { ReactNode } from "react";
import { t } from "../i18n";
import type { Lang } from "../state/prefs";

export type QuickReadPayload =
  | {
      vi?: string;
      en?: string;
      conclusion_vi?: string;
      conclusion_en?: string;
      evidence_vi?: string;
      evidence_en?: string;
      caveat_vi?: string;
      caveat_en?: string;
    }
  | string
  | null
  | undefined;

/** True if token is mostly numeric (mono); symbols stay UI sans. */
function looksNumeric(s: string): boolean {
  return /[\d]/.test(s) && /[\d.,+\-–—%]|tr\b|tỷ\b|bps\b|min\b|phút\b/i.test(s);
}

/** Render ⟨n⟩ as mono; **nums** mono; **words** UI bold; plain text neutral. */
export function renderQuickParts(text: string): ReactNode[] {
  const parts = text.split(/(\*\*[^*]+\*\*|⟨[^⟩]*⟩)/g).filter((p) => p.length > 0);
  return parts.map((p, i) => {
    if (p.startsWith("⟨") && p.endsWith("⟩")) {
      return (
        <strong key={i} className="uc-qr-num">
          {p.slice(1, -1)}
        </strong>
      );
    }
    if (p.startsWith("**") && p.endsWith("**")) {
      const inner = p.slice(2, -2);
      return (
        <strong key={i} className={looksNumeric(inner) ? "uc-qr-num" : "uc-qr-bold"}>
          {inner}
        </strong>
      );
    }
    return <span key={i}>{p}</span>;
  });
}

function pick(
  payload: Exclude<QuickReadPayload, string | null | undefined>,
  lang: Lang,
  keys: [string, string],
): string {
  const a = (payload as Record<string, string | undefined>)[keys[0]];
  const b = (payload as Record<string, string | undefined>)[keys[1]];
  if (lang === "en") return a || b || "";
  return b || a || "";
}

export function QuickRead({
  lang,
  payload,
}: {
  lang: Lang;
  payload: QuickReadPayload;
}) {
  if (!payload) return null;

  if (typeof payload === "string") {
    if (!payload) return null;
    return (
      <div className="uc-quick-read" data-testid="quick-read">
        <div className="uc-qr-line uc-qr-conclusion">
          <span className="uc-qr-label">{t(lang, "quickRead.conclusion")}</span>
          <span className="uc-qr-body">{renderQuickParts(payload)}</span>
        </div>
      </div>
    );
  }

  const conclusion =
    pick(payload, lang, ["conclusion_en", "conclusion_vi"]) ||
    (lang === "en" ? payload.en || payload.vi : payload.vi || payload.en) ||
    "";
  const evidence = pick(payload, lang, ["evidence_en", "evidence_vi"]);
  let caveat = pick(payload, lang, ["caveat_en", "caveat_vi"]);
  // Strip legacy "Lưu ý:" / "Note:" prefix from caveat
  caveat = caveat.replace(/^(Lưu ý|Note):\s*/i, "").trim();

  if (!conclusion && !evidence && !caveat) return null;

  return (
    <div className="uc-quick-read" data-testid="quick-read">
      {conclusion ? (
        <div className="uc-qr-line uc-qr-conclusion">
          <span className="uc-qr-label">{t(lang, "quickRead.conclusion")}</span>
          <span className="uc-qr-body">{renderQuickParts(conclusion)}</span>
        </div>
      ) : null}
      {evidence ? (
        <div className="uc-qr-line uc-qr-evidence">
          <span className="uc-qr-label">{t(lang, "quickRead.evidence")}</span>
          <span className="uc-qr-body">{renderQuickParts(evidence)}</span>
        </div>
      ) : null}
      {caveat ? (
        <div className="uc-qr-line uc-qr-note">
          <span className="uc-qr-warn-tag">{t(lang, "quickRead.note")}</span>
          <span className="uc-caveat">{renderQuickParts(caveat)}</span>
        </div>
      ) : null}
    </div>
  );
}
