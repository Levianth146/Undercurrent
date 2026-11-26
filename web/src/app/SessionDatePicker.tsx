import { useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiGet } from "../api/client";
import { t } from "../i18n";
import type { Lang } from "../state/prefs";

type Calendar = { data_sessions?: string[]; holidays?: string[] };

export function useSessionCalendar() {
  return useQuery({
    queryKey: ["calendar"],
    queryFn: () => apiGet<Calendar>("/calendar"),
    staleTime: 60_000,
  });
}

/** Neighbouring data session (-1 = previous, +1 = next), or null at the edge. */
export function stepSession(sessions: string[], current: string, dir: -1 | 1): string | null {
  if (!sessions.length) return null;
  if (dir < 0) {
    for (let i = sessions.length - 1; i >= 0; i--) if (sessions[i]! < current) return sessions[i]!;
    return null;
  }
  for (const s of sessions) if (s > current) return s;
  return null;
}

/** Accept ISO (2026-11-19) or vi day-first (19/11/2026). */
export function parseSessionInput(raw: string): string | null {
  const s = raw.trim();
  if (/^\d{4}-\d{2}-\d{2}$/.test(s)) return s;
  const m = /^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec(s);
  if (!m) return null;
  return `${m[3]}-${m[2]!.padStart(2, "0")}-${m[1]!.padStart(2, "0")}`;
}

function iso(y: number, m: number, d: number): string {
  return `${y}-${String(m + 1).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
}

function MonthGrid({
  lang,
  month,
  selected,
  sessions,
  holidays,
  onPick,
}: {
  lang: Lang;
  month: { y: number; m: number };
  selected: string;
  sessions: Set<string>;
  holidays: Set<string>;
  onPick: (d: string) => void;
}) {
  const first = new Date(Date.UTC(month.y, month.m, 1));
  const lead = (first.getUTCDay() + 6) % 7;
  const days = new Date(Date.UTC(month.y, month.m + 1, 0)).getUTCDate();
  const cells: (number | null)[] = [
    ...Array.from({ length: lead }, () => null),
    ...Array.from({ length: days }, (_, i) => i + 1),
  ];
  const head = t(lang, "cal.weekdays").split(",");
  return (
    <div className="uc-cal-grid" role="grid">
      {head.map((h) => (
        <span key={h} className="uc-cal-head" role="columnheader">
          {h}
        </span>
      ))}
      {cells.map((d, i) => {
        if (d == null) return <span key={`x${i}`} />;
        const key = iso(month.y, month.m, d);
        const dow = (lead + d - 1) % 7;
        const weekend = dow >= 5;
        const holiday = holidays.has(key);
        const hasData = sessions.has(key);
        const why = holiday
          ? t(lang, "cal.holiday")
          : weekend
            ? t(lang, "cal.weekend")
            : !hasData
              ? t(lang, "cal.noData")
              : undefined;
        return (
          <button
            key={key}
            type="button"
            role="gridcell"
            className="uc-cal-day"
            disabled={!hasData}
            data-selected={key === selected || undefined}
            data-holiday={holiday || undefined}
            aria-selected={key === selected}
            title={why}
            data-testid={`context-cal-day-${key}`}
            onClick={() => onPick(key)}
          >
            {d}
          </button>
        );
      })}
    </div>
  );
}

/**
 * Session date limited to sessions that have stored data: ◀ ▶ step between
 * sessions, ←/→ on the field does the same, the calendar disables weekends,
 * holidays and days without data.
 */
export function SessionDatePicker({
  lang,
  value,
  onChange,
  disabled,
}: {
  lang: Lang;
  value: string;
  onChange: (d: string) => void;
  disabled?: boolean;
}) {
  const cal = useSessionCalendar();
  const sessions = useMemo(() => cal.data?.body.data?.data_sessions || [], [cal.data]);
  const sessionSet = useMemo(() => new Set(sessions), [sessions]);
  const holidays = useMemo(() => new Set(cal.data?.body.data?.holidays || []), [cal.data]);
  const [draft, setDraft] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const [pos, setPos] = useState({ top: 0, left: 0 });
  const [month, setMonth] = useState(() => ({
    y: Number(value.slice(0, 4)),
    m: Number(value.slice(5, 7)) - 1,
  }));
  const boxRef = useRef<HTMLDivElement>(null);
  const prev = stepSession(sessions, value, -1);
  const next = stepSession(sessions, value, 1);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (!boxRef.current?.contains(e.target as Node)) setOpen(false);
    };
    window.addEventListener("mousedown", onDown);
    return () => window.removeEventListener("mousedown", onDown);
  }, [open]);

  const accept = (d: string) => !sessions.length || sessionSet.has(d);
  const go = (d: string | null) => {
    if (!d || disabled) return;
    setDraft(null);
    onChange(d);
  };
  const toggleCal = () => {
    if (!open) {
      setMonth({ y: Number(value.slice(0, 4)), m: Number(value.slice(5, 7)) - 1 });
      const r = boxRef.current?.getBoundingClientRect();
      if (r) setPos({ top: r.bottom + 2, left: r.left });
    }
    setOpen((o) => !o);
  };
  const shiftMonth = (k: number) =>
    setMonth(({ y, m }) => {
      const n = y * 12 + m + k;
      return { y: Math.floor(n / 12), m: n % 12 };
    });
  const parsed = draft != null ? parseSessionInput(draft) : null;
  const invalid = draft != null && (parsed == null || !accept(parsed));
  const monthLabel = new Date(Date.UTC(month.y, month.m, 1)).toLocaleDateString(
    lang === "en" ? "en-GB" : "vi-VN",
    { month: "long", year: "numeric", timeZone: "UTC" },
  );

  return (
    <div className="uc-date-control" ref={boxRef} role="group" aria-label={t(lang, "context.date")}>
      <span className="uc-date-label">{t(lang, "context.date")}</span>
      <button
        type="button"
        className="uc-date-step"
        disabled={disabled || !prev}
        onClick={() => go(prev)}
        aria-label={t(lang, "cal.prev")}
        title={prev ? `${t(lang, "cal.prev")}: ${prev}` : t(lang, "cal.prev")}
        data-testid="context-date-prev"
      >
        ◀
      </button>
      <input
        value={draft ?? value}
        disabled={disabled}
        aria-label={t(lang, "context.date")}
        aria-invalid={invalid || undefined}
        aria-keyshortcuts="ArrowLeft ArrowRight"
        title={t(lang, "cal.keysHint")}
        spellCheck={false}
        data-testid="context-date"
        className="uc-date-input"
        onChange={(e) => {
          const raw = e.target.value;
          setDraft(raw);
          const d = parseSessionInput(raw);
          if (d && accept(d)) {
            onChange(d);
            setDraft(null);
          }
        }}
        onBlur={() => setDraft(null)}
        onKeyDown={(e) => {
          if (e.key === "ArrowLeft" && !e.shiftKey) {
            e.preventDefault();
            go(prev);
          } else if (e.key === "ArrowRight" && !e.shiftKey) {
            e.preventDefault();
            go(next);
          } else if (e.key === "Escape") {
            setDraft(null);
            setOpen(false);
          }
        }}
      />
      <button
        type="button"
        className="uc-date-step"
        disabled={disabled || !next}
        onClick={() => go(next)}
        aria-label={t(lang, "cal.next")}
        title={next ? `${t(lang, "cal.next")}: ${next}` : t(lang, "cal.next")}
        data-testid="context-date-next"
      >
        ▶
      </button>
      <button
        type="button"
        className="uc-date-step"
        disabled={disabled}
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-label={t(lang, "cal.open")}
        title={t(lang, "cal.open")}
        onClick={toggleCal}
        data-testid="context-date-cal"
      >
        ▾
      </button>
      {open ? (
        <div
          className="uc-cal"
          style={pos}
          role="dialog"
          aria-label={t(lang, "cal.open")}
          data-testid="context-cal"
          onKeyDown={(e) => {
            if (e.key === "Escape") setOpen(false);
          }}
        >
          <div className="uc-cal-nav">
            <button type="button" onClick={() => shiftMonth(-1)} aria-label={t(lang, "cal.prevMonth")}>
              ‹
            </button>
            <span>{monthLabel}</span>
            <button type="button" onClick={() => shiftMonth(1)} aria-label={t(lang, "cal.nextMonth")}>
              ›
            </button>
          </div>
          <MonthGrid
            lang={lang}
            month={month}
            selected={value}
            sessions={sessionSet}
            holidays={holidays}
            onPick={(d) => {
              go(d);
              setOpen(false);
            }}
          />
          <div className="uc-cal-legend">{t(lang, "cal.legend")}</div>
        </div>
      ) : null}
    </div>
  );
}
