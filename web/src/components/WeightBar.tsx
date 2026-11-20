/** Portfolio weight bar — colour by limit band + 20%/30% guide lines. */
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
  // Scale so reject sits at ~75% of track; headroom above 30%
  const scale = Math.max(reject * 1.25, w ?? 0, 0.4);
  const pct = w == null ? 0 : Math.min(100, (Math.abs(w) / scale) * 100);
  const warnPct = (warn / scale) * 100;
  const rejectPct = (reject / scale) * 100;
  const band =
    w == null ? "neutral" : w > reject ? "reject" : w > warn ? "warn" : "neutral";
  const color =
    band === "reject" ? "var(--down)" : band === "warn" ? "var(--warn)" : "var(--muted)";
  return (
    <span
      className={`uc-in-cell-bar uc-weight-bar uc-weight-${band}`}
      title={`${text} · ${Math.round(warn * 100)}%/${Math.round(reject * 100)}%`}
    >
      <i style={{ width: `${pct}%`, background: color }} />
      <b className="uc-weight-guide" style={{ left: `${warnPct}%` }} aria-hidden />
      <b
        className="uc-weight-guide uc-weight-guide-reject"
        style={{ left: `${rejectPct}%` }}
        aria-hidden
      />
      <span style={{ position: "relative" }}>{text}</span>
    </span>
  );
}
