/** Portfolio weight bar — track + guides left; % text right (no overlap). */
export function WeightBar({
  weight,
  warn = 0.2,
  reject = 0.3,
  text,
}: {
  weight: number | null | undefined;
  warn?: number;
  reject?: number;
  text: string;
}) {
  const w = weight == null || !Number.isFinite(weight) ? null : Number(weight);
  const scale = Math.max(reject * 1.25, w ?? 0, 0.4);
  const pct = w == null ? 0 : Math.min(100, (Math.abs(w) / scale) * 100);
  const warnPct = (warn / scale) * 100;
  const rejectPct = (reject / scale) * 100;
  const band =
    w == null ? "neutral" : w > reject ? "reject" : w > warn ? "warn" : "neutral";
  const color =
    band === "reject" ? "var(--lv-reject)" : band === "warn" ? "var(--lv-warn)" : "var(--muted)";
  return (
    <span
      className={`uc-weight-bar uc-weight-${band}`}
      title={`${text} · ${Math.round(warn * 100)}%/${Math.round(reject * 100)}%`}
    >
      <span className="uc-weight-track" aria-hidden>
        <i style={{ width: `${pct}%`, background: color }} />
        <b className="uc-weight-guide" style={{ left: `${warnPct}%` }} />
        <b className="uc-weight-guide uc-weight-guide-reject" style={{ left: `${rejectPct}%` }} />
      </span>
      <span className="uc-weight-pct">{text}</span>
    </span>
  );
}
