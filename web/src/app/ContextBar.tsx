import { useQuery } from "@tanstack/react-query";
import { apiGet } from "../api/client";
import { formatClock, formatMarketTs } from "../format/time";
import { t } from "../i18n";
import type { Lang } from "../state/prefs";
import { FIXED_SLOTS, snapSlot } from "../state/slot";

type ContextData = {
  session_date?: string;
  market?: {
    code?: string;
    is_trading_day?: boolean;
    phase?: string | null;
    label_vi?: string;
    label_en?: string;
  };
  engine_config_hash?: string | null;
  freshness?: {
    last_ingest_session?: string | null;
    last_ingest_at?: string | null;
    last_engine_session?: string | null;
    source?: string;
  };
};

function Chip({
  label,
  value,
  title,
  testId,
}: {
  label: string;
  value: string;
  title?: string;
  testId?: string;
}) {
  return (
    <span className="uc-context-chip" title={title || `${label}: ${value}`} data-testid={testId}>
      <span className="uc-context-chip-label">{label}</span>
      <span className="uc-context-chip-value">{value}</span>
    </span>
  );
}

/** Always-visible global context: session, market calendar, config_hash, ingest freshness. */
export function ContextBar({
  lang,
  date,
  slot,
  pinned,
  onDate,
  onSlot,
  onTogglePin,
  refreshKey,
}: {
  lang: Lang;
  date: string;
  slot: string;
  pinned: boolean;
  onDate: (d: string) => void;
  onSlot: (s: string) => void;
  onTogglePin: () => void;
  refreshKey: number;
}) {
  const q = useQuery({
    queryKey: ["context-bar", date, refreshKey],
    queryFn: () => apiGet<ContextData>(`/context?session_date=${encodeURIComponent(date)}`),
  });
  const data = q.data?.body.data;
  const market = data?.market;
  const marketLabel =
    lang === "en"
      ? market?.label_en || market?.code || "—"
      : market?.label_vi || market?.code || "—";
  const hash = (data?.engine_config_hash || "").slice(0, 8) || "—";
  const freshSession = data?.freshness?.last_ingest_session || "—";
  const freshAt = data?.freshness?.last_ingest_at
    ? formatClock(data.freshness.last_ingest_at)
    : "—";

  return (
    <div className="uc-context-bar" data-testid="context-bar">
      <label>
        {t(lang, "context.date")}{" "}
        <input
          value={date}
          onChange={(e) => onDate(e.target.value)}
          style={{ width: 110, fontFamily: "var(--font-mono)" }}
          data-testid="context-date"
        />
      </label>
      <label>
        {t(lang, "context.slot")}{" "}
        <select
          value={snapSlot(slot)}
          onChange={(e) => onSlot(e.target.value)}
          style={{ width: 72, fontFamily: "var(--font-mono)" }}
          data-testid="context-slot"
        >
          {FIXED_SLOTS.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
      </label>
      <button type="button" onClick={onTogglePin} data-testid="pin-toggle">
        {pinned ? t(lang, "pin.unpin") : t(lang, "pin.pin")}
      </button>
      <Chip
        label={t(lang, "context.market")}
        value={marketLabel}
        title={`${t(lang, "context.market")}: ${market?.code || "—"}`}
        testId="context-market"
      />
      <Chip
        label={t(lang, "context.hash")}
        value={hash}
        title={data?.engine_config_hash || undefined}
        testId="context-hash"
      />
      <Chip
        label={t(lang, "context.freshness")}
        value={`${freshSession} · ${freshAt}`}
        title={`${t(lang, "context.freshness.tip")}: ${formatMarketTs(data?.freshness?.last_ingest_at || null)}`}
        testId="context-freshness"
      />
    </div>
  );
}
