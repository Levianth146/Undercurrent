import { useQuery } from "@tanstack/react-query";
import { apiGet } from "../api/client";
import { formatClockHm, formatMarketTs } from "../format/time";
import { t } from "../i18n";
import type { Lang } from "../state/prefs";
import { FIXED_SLOTS, snapSlot } from "../state/slot";

type ContextData = {
  session_date?: string;
  today?: { date?: string; code?: string };
  slot_phase?: { at?: string | null; code?: string | null };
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
  const snapped = snapSlot(slot);
  const q = useQuery({
    queryKey: ["context-bar", date, snapped, refreshKey],
    queryFn: () =>
      apiGet<ContextData>(
        `/context?session_date=${encodeURIComponent(date)}&at=${encodeURIComponent(snapped)}`,
      ),
  });
  const data = q.data?.body.data;
  const todayIso = data?.today?.date || "";
  const todayDm = todayIso ? `${todayIso.slice(8, 10)}/${todayIso.slice(5, 7)}` : "—";
  const todayLabel = t(lang, "context.today").replace("{d}", todayDm);
  const todayValue = data?.today?.code ? t(lang, `context.today.${data.today.code}`) : "—";
  const phaseCode = data?.slot_phase?.code;
  const phaseValue = q.isLoading
    ? "—"
    : phaseCode
      ? t(lang, `phase.${phaseCode}`)
      : t(lang, "phase.none");
  const hash = (data?.engine_config_hash || "").slice(0, 8) || "—";
  const freshIso = data?.freshness?.last_ingest_session || "";
  const freshSession = freshIso ? `${freshIso.slice(8, 10)}/${freshIso.slice(5, 7)}` : "—";
  const freshAt = data?.freshness?.last_ingest_at
    ? formatClockHm(data.freshness.last_ingest_at)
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
          value={snapped}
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
        label={t(lang, "context.slotPhase")}
        value={phaseValue}
        testId="context-slot-phase"
      />
      <Chip label={`${todayLabel}:`} value={todayValue} testId="context-market" />
      <Chip
        label={t(lang, "context.hash")}
        value={hash}
        title={data?.engine_config_hash || undefined}
        testId="context-hash"
      />
      <Chip
        label={t(lang, "context.freshness")}
        value={`${freshSession} ${freshAt}`}
        title={`${t(lang, "context.freshness.tip")}: ${formatMarketTs(data?.freshness?.last_ingest_at || null)}`}
        testId="context-freshness"
      />
    </div>
  );
}
