/** In-cell magnitude bar — data ink, not decoration. */
export function InCellBar({
  value,
  max,
  text,
  tone = "accent",
}: {
  value: number | null | undefined;
  max: number;
  text: string;
  tone?: "accent" | "up" | "down" | "warn";
}) {
  const v = value == null || !Number.isFinite(value) ? 0 : Math.abs(Number(value));
  const pct = max > 0 ? Math.min(100, (v / max) * 100) : 0;
  const color =
    tone === "up"
      ? "var(--up)"
      : tone === "down"
        ? "var(--down)"
        : tone === "warn"
          ? "var(--warn)"
          : "var(--accent)";
  return (
    <span className="uc-in-cell-bar">
      <i style={{ width: `${pct}%`, background: color }} />
      <span style={{ position: "relative" }}>{text}</span>
    </span>
  );
}
