const KEY = "uc.marketing";

/** Landing Marketing Mode — ON unless the visitor turned it off. */
export function loadMarketing(): boolean {
  try {
    return localStorage.getItem(KEY) !== "off";
  } catch {
    return true;
  }
}

export function saveMarketing(on: boolean): void {
  try {
    localStorage.setItem(KEY, on ? "on" : "off");
  } catch {
    // storage blocked (private mode / quota): toggle still works for this visit
  }
}
