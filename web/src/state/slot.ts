/** Continuous session slots 09:30–14:25 inclusive. */
export function isValidSlot(hhmm: string): boolean {
  const m = /^([01]\d|2[0-3]):([0-5]\d)$/.exec(hhmm);
  if (!m) return false;
  const mins = Number(m[1]) * 60 + Number(m[2]);
  return mins >= 9 * 60 + 30 && mins <= 14 * 60 + 25;
}
