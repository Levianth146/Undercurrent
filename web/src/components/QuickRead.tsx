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

export type QuickReadStat = {
  /** Stats sharing a group render as one headed list; groups never interleave. */
  group?: string;
  label: string;
  value: string;
  /** Optional magnitude for a mini bar (0..barMax). */
  bar?: number;
  barMax?: number;
  tone?: "up" | "down" | "accent";
};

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

function StatRow({ s }: { s: QuickReadStat }) {
  const max = s.barMax && s.barMax > 0 ? s.barMax : 0;
  const pct =
    max > 0 && s.bar != null && Number.isFinite(s.bar)
      ? Math.min(100, (Math.abs(s.bar) / max) * 100)
      : 0;
  const tone = s.tone || "accent";
  const barColor =
    tone === "up" ? "var(--up)" : tone === "down" ? "var(--down)" : "var(--accent)";
  return (
    <div className="uc-qr-stat">
      {s.label ? <span className="uc-qr-stat-label">{s.label}</span> : null}
      <span className="uc-qr-stat-value-wrap">
        {max > 0 ? (
          <i className="uc-qr-stat-bar" style={{ width: `${pct}%`, background: barColor }} />
        ) : null}
        <span className="uc-qr-stat-value">{s.value}</span>
      </span>
    </div>
  );
}

function Stats({ stats }: { stats: QuickReadStat[] }) {
  const groups = new Map<string, QuickReadStat[]>();
  for (const s of stats) {
    const key = s.group ?? "";
    groups.set(key, [...(groups.get(key) ?? []), s]);
  }
  const rows = (list: QuickReadStat[]) =>
    list.map((s, i) => <StatRow key={`${s.label}-${s.value}-${i}`} s={s} />);
  return (
    <div className="uc-quick-read-stats" data-testid="quick-read-stats">
      {groups.has("")
        ? rows(stats)
        : [...groups].map(([name, list]) => (
            <div key={name} className="uc-qr-group" data-qr-group={name}>
              <span className="uc-qr-group-head">{name}</span>
              {rows(list)}
            </div>
          ))}
    </div>
  );
}

export function QuickRead({
  lang,
  payload,
  stats,
}: {
  lang: Lang;
  payload: QuickReadPayload;
  stats?: QuickReadStat[];
}) {
  if (!payload && !(stats && stats.length)) return null;

  const renderBody = () => {
    if (!payload) return null;
    if (typeof payload === "string") {
      if (!payload) return null;
      return (
        <div className="uc-qr-line uc-qr-conclusion">
          <span className="uc-qr-label">{t(lang, "quickRead.conclusion")}</span>
          <span className="uc-qr-body">{renderQuickParts(payload)}</span>
        </div>
      );
    }

    const conclusion =
      pick(payload, lang, ["conclusion_en", "conclusion_vi"]) ||
      (lang === "en" ? payload.en || payload.vi : payload.vi || payload.en) ||
      "";
    const evidence = pick(payload, lang, ["evidence_en", "evidence_vi"]);
    let caveat = pick(payload, lang, ["caveat_en", "caveat_vi"]);
    caveat = caveat.replace(/^(Lưu ý|Note):\s*/i, "").trim();

    if (!conclusion && !evidence && !caveat) return null;

    return (
      <>
        {conclusion ? (
          <div className="uc-qr-line uc-qr-conclusion">
            <span className="uc-qr-label">{t(lang, "quickRead.conclusion")}</span>
            {conclusion.includes("\n") || conclusion.includes("•") ? (
              <ul className="uc-qr-bullets" data-testid="quick-read-bullets">
                {conclusion
                  .split("\n")
                  .map((ln) => ln.replace(/^[•\-\*]\s*/, "").trim())
                  .filter(Boolean)
                  .map((ln, i) => (
                    <li key={i} className="uc-qr-bullet">
                      {renderQuickParts(ln)}
                    </li>
                  ))}
              </ul>
            ) : (
              <span className="uc-qr-body">{renderQuickParts(conclusion)}</span>
            )}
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
      </>
    );
  };

  const body = renderBody();
  if (!body && !(stats && stats.length)) return null;

  return (
    <div className="uc-quick-read" data-testid="quick-read">
      <div className="uc-quick-read-main">{body}</div>
      {stats && stats.length ? <Stats stats={stats} /> : null}
    </div>
  );
}
