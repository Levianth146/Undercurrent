import { useQuery } from "@tanstack/react-query";
import { apiGet } from "../api/client";
import { t } from "../i18n";
import type { Lang } from "../state/prefs";
import type { ModuleId } from "./moduleRegistry";

export type LifecycleStep = {
  id: string;
  status: "ok" | "missing";
  empty?: boolean;
  label_vi?: string;
  label_en?: string;
  module?: ModuleId;
  summary?: Record<string, unknown> | null;
};

type LifecycleData = {
  order_id?: number;
  symbol?: string;
  session_date?: string;
  config_hash?: string;
  steps?: LifecycleStep[];
};

const STEP_ORDER = ["pretrade", "order", "fill", "tca", "position", "risk"] as const;

/** Pre-trade → Order → Fill → TCA → Position → Risk. Click opens focused module. */
export function LifecycleStrip({
  lang,
  orderId,
  refreshKey,
  onStep,
}: {
  lang: Lang;
  orderId: string | null;
  refreshKey: number;
  onStep: (step: LifecycleStep) => void;
}) {
  const q = useQuery({
    queryKey: ["order-lifecycle", orderId, refreshKey],
    queryFn: () => apiGet<LifecycleData>(`/orders/${orderId}/lifecycle`),
    enabled: !!orderId,
  });

  if (!orderId) {
    return (
      <div className="uc-lifecycle" data-testid="lifecycle-strip" data-empty="1">
        <span className="uc-lifecycle-title">{t(lang, "lifecycle.title")}</span>
        <span className="uc-lifecycle-hint">{t(lang, "lifecycle.pickOrder")}</span>
      </div>
    );
  }

  const steps = q.data?.body.data?.steps || [];
  const byId = Object.fromEntries(steps.map((s) => [s.id, s]));
  const sym = q.data?.body.data?.symbol;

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
        </span>
      </span>
      <ol className="uc-lifecycle-steps">
        {STEP_ORDER.map((id, i) => {
          const step = byId[id];
          const missing = !step || step.status === "missing";
          const label = missing
            ? t(lang, `lifecycle.${id}`) + " — " + t(lang, "lifecycle.missing")
            : lang === "en"
              ? step.label_en || t(lang, `lifecycle.${id}`)
              : step.label_vi || t(lang, `lifecycle.${id}`);
          return (
            <li key={id}>
              {i > 0 ? <span className="uc-lifecycle-arrow" aria-hidden="true">→</span> : null}
              <button
                type="button"
                className="uc-lifecycle-step"
                data-testid={`lifecycle-step-${id}`}
                data-status={missing ? "missing" : "ok"}
                disabled={q.isLoading}
                onClick={() => step && onStep(step)}
                title={label}
              >
                <span className="uc-lifecycle-step-label">{t(lang, `lifecycle.${id}`)}</span>
                {missing ? (
                  <span className="uc-lifecycle-missing">{t(lang, "lifecycle.missing")}</span>
                ) : (
                  <span className="uc-lifecycle-ok">✓</span>
                )}
              </button>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
