/** Display market timestamps GMT+7. Full: date+time; clock: HH:MM:SS. */

export function formatMarketTs(iso: string | null | undefined): string {
  if (!iso) return "—";
  try {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    const parts = new Intl.DateTimeFormat("en-GB", {
      timeZone: "Asia/Ho_Chi_Minh",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hour12: false,
    }).formatToParts(d);
    const g = (t: string) => parts.find((p) => p.type === t)?.value ?? "";
    return `${g("year")}-${g("month")}-${g("day")} ${g("hour")}:${g("minute")}:${g("second")}+07:00`;
  } catch {
    return iso;
  }
}

/** Clock without seconds — chart category / heatmap X: 09:15 */
export function formatClockHm(iso: string | null | undefined): string {
  const full = formatClock(iso);
  if (full === "—") return full;
  const m = full.match(/^(\d{2}:\d{2})/);
  return m ? m[1]! : full.slice(0, 5);
}

/** Clock-only display for grids: 09:15:02 */
export function formatClock(iso: string | null | undefined): string {
  if (!iso) return "—";
  try {
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) {
      const m = String(iso).match(/(\d{2}:\d{2}:\d{2})/);
      return m ? m[1] : "—";
    }
    const parts = new Intl.DateTimeFormat("en-GB", {
      timeZone: "Asia/Ho_Chi_Minh",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hour12: false,
    }).formatToParts(d);
    const g = (t: string) => parts.find((p) => p.type === t)?.value ?? "";
    return `${g("hour")}:${g("minute")}:${g("second")}`;
  } catch {
    return "—";
  }
}
