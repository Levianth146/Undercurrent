import { snapSlot } from "./slot";

export type SharedContext = {
  date: string;
  slot: string;
  symbol?: string;
};

const KEY = "uc.sharedContext";
/** Latest complete fixture session (PLAN/DoD). */
const DEFAULT: SharedContext = { date: "2026-11-19", slot: "10:30" };

export function loadSharedContext(): SharedContext {
  try {
    const raw = localStorage.getItem(KEY);
    if (!raw) return { ...DEFAULT };
    const parsed = { ...DEFAULT, ...JSON.parse(raw) } as SharedContext;
    return { ...parsed, slot: snapSlot(parsed.slot) };
  } catch {
    return { ...DEFAULT };
  }
}

export function saveSharedContext(ctx: SharedContext): void {
  localStorage.setItem(KEY, JSON.stringify(ctx));
}
