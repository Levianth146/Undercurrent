export type SharedContext = {
  date: string;
  slot: string;
  symbol?: string;
};

const KEY = "uc.sharedContext";
const DEFAULT: SharedContext = { date: "2026-11-16", slot: "10:30" };

export function loadSharedContext(): SharedContext {
  try {
    const raw = localStorage.getItem(KEY);
    if (!raw) return { ...DEFAULT };
    return { ...DEFAULT, ...JSON.parse(raw) };
  } catch {
    return { ...DEFAULT };
  }
}

export function saveSharedContext(ctx: SharedContext): void {
  localStorage.setItem(KEY, JSON.stringify(ctx));
}
