export type PinState = {
  pinned: boolean;
  date?: string;
  slot?: string;
};

const KEY = "uc.pins";

export function loadPins(): Record<string, PinState> {
  try {
    return JSON.parse(localStorage.getItem(KEY) || "{}");
  } catch {
    return {};
  }
}

export function savePins(pins: Record<string, PinState>): void {
  localStorage.setItem(KEY, JSON.stringify(pins));
}

export function effectiveContext(
  shared: { date: string; slot: string },
  pin: PinState | undefined,
): { date: string; slot: string } {
  if (pin?.pinned && pin.date && pin.slot) {
    return { date: pin.date, slot: pin.slot };
  }
  return { date: shared.date, slot: shared.slot };
}
