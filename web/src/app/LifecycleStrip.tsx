import { formatQty } from "../format/qty";
import { t } from "../i18n";
import type { Lang } from "../state/prefs";
import type { ModuleId } from "./moduleRegistry";

export type LifecycleStep = {
  id: string;
  status: "ok" | "missing" | "na";
  empty?: boolean;
  label_vi?: string;
  label_en?: string;
  module?: ModuleId;
  summary?: Record<string, unknown> | null;
};

export type LifecycleData = {
  order_id?: number;
  symbol?: string;
  session_date?: string;
  config_hash?: string;
  steps?: LifecycleStep[];
};

const STEP_ORDER = ["pretrade", "order", "fill", "tca", "position", "risk"] as const;

/** Pre-trade → Order → Fill → TCA → Position → Risk. Rendered only with a focused order. */
export function LifecycleStrip({
  lang,
  orderId,
  data,
  loading,
  activeModule,
  onStep,
  onClear,
}: {
  lang: Lang;
  orderId: string;
  data: LifecycleData | undefined;
  loading: boolean;
  activeModule: ModuleId;
  onStep: (step: LifecycleStep) => void;
  onClear: () => void;
}) {
  const steps = data?.steps || [];
  const byId = Object.fromEntries(steps.map((s) => [s.id, s]));
  const sym = data?.symbol;
  const orderStatus = String(byId.order?.summary?.status || "").toUpperCase();
  const naNote = steps.some((s) => s.status === "na")
    ? t(lang, `lifecycle.naNote.${orderStatus === "REJECTED" ? "REJECTED" : "CANCELLED"}`)
    : null;
  const session = data?.session_date
    ? `${data.session_date.slice(8, 10)}/${data.session_date.slice(5, 7)}`
    : "";

  return (
    <div
      className="uc-lifecycle"
      data-testid="lifecycle-strip"
      data-order={orderId}
      aria-label={t(lang, "lifecycle.title")}
    >
      <span className="uc-lifecycle-title">
        {t(lang, "lifecycle.title")}
        <span className="uc-lifecycle-meta">
          #{orderId}
          {sym ? ` · ${sym}` : ""}
          {session ? ` · ${session}` : ""}
        </span>
      </span>
      <ol className="uc-lifecycle-steps">
        {STEP_ORDER.map((id, i) => {
          const step = byId[id];
          const status = step?.status ?? "missing";
          const base =
            lang === "en"
              ? step?.label_en || t(lang, `lifecycle.${id}`)
              : step?.label_vi || t(lang, `lifecycle.${id}`);
          const delta = id === "position" ? step?.summary?.delta_qty : undefined;
          const label =
            typeof delta === "number"
              ? `${base}: ${delta > 0 ? "+" : ""}${formatQty(delta, lang)} ${t(lang, "lifecycle.fromThisOrder")}`
              : base;
          const current = !!step?.module && step.module === activeModule;
          return (
            <li key={id}>
              {i > 0 ? <span className="uc-lifecycle-arrow" aria-hidden="true">→</span> : null}
              <button
                type="button"
                className="uc-lifecycle-step"
                data-testid={`lifecycle-step-${id}`}
                data-status={status}
                data-current={current ? "1" : "0"}
                aria-current={current ? "step" : undefined}
                disabled={loading || !step}
                onClick={() => step && onStep(step)}
                title={label}
              >
                <span className="uc-lifecycle-step-label">{t(lang, `lifecycle.${id}`)}</span>
                {loading ? (
                  <span className="uc-lifecycle-missing">{t(lang, "state.loading")}</span>
                ) : status === "ok" ? (
                  <span className="uc-lifecycle-ok">✓</span>
                ) : status === "na" ? (
                  <span className="uc-lifecycle-missing" aria-hidden="true">—</span>
                ) : (
                  <span className="uc-lifecycle-missing">{t(lang, "lifecycle.missing")}</span>
                )}
              </button>
            </li>
          );
        })}
      </ol>
      {naNote ? (
        <span className="uc-lifecycle-note" data-testid="lifecycle-na-note">
          {naNote}
        </span>
      ) : null}
      <button
        type="button"
        className="uc-lifecycle-clear"
        data-testid="lifecycle-clear"
        onClick={onClear}
        aria-label={t(lang, "lifecycle.clear")}
        title={t(lang, "lifecycle.clear")}
      >
        ×
      </button>
    </div>
  );
}
