/** Fixed ranking / context slots (same as analytics FIXED_TIMES). */
export const FIXED_SLOTS = ["09:30", "10:30", "11:25", "13:30", "14:25"] as const;

export type FixedSlot = (typeof FIXED_SLOTS)[number];

function parseMins(hhmm: string): number | null {
  const m = /^([01]\d|2[0-3]):([0-5]\d)$/.exec(hhmm.trim());
  if (!m) return null;
  return Number(m[1]) * 60 + Number(m[2]);
}

export function isValidSlot(hhmm: string): boolean {
  return (FIXED_SLOTS as readonly string[]).includes(hhmm);
}

/** Snap arbitrary HH:MM to the nearest fixed slot (13:04 → 13:30). */
export function snapSlot(hhmm: string): FixedSlot {
  if (isValidSlot(hhmm)) return hhmm as FixedSlot;
  const mins = parseMins(hhmm);
  if (mins == null) return FIXED_SLOTS[1]; // 10:30 default
  let best: FixedSlot = FIXED_SLOTS[0];
  let bestDist = Infinity;
  for (const s of FIXED_SLOTS) {
    const sm = parseMins(s)!;
    const d = Math.abs(sm - mins);
    // On a tie, prefer the later slot (10:00 → 10:30).
    if (d < bestDist || (d === bestDist && sm > parseMins(best)!)) {
      bestDist = d;
      best = s;
    }
  }
  return best;
}
