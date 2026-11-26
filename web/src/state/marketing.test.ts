import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { loadMarketing, saveMarketing } from "./marketing";

function memoryStorage(): Storage {
  const m = new Map<string, string>();
  return {
    get length() {
      return m.size;
    },
    clear: () => m.clear(),
    getItem: (k) => m.get(k) ?? null,
    key: (i) => [...m.keys()][i] ?? null,
    removeItem: (k) => void m.delete(k),
    setItem: (k, v) => void m.set(k, String(v)),
  };
}

describe("marketing mode preference", () => {
  beforeEach(() => {
    vi.stubGlobal("localStorage", memoryStorage());
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("defaults to ON and persists OFF", () => {
    expect(loadMarketing()).toBe(true);
    saveMarketing(false);
    expect(loadMarketing()).toBe(false);
    saveMarketing(true);
    expect(loadMarketing()).toBe(true);
  });

  it("survives blocked storage", () => {
    const blocked = memoryStorage();
    blocked.getItem = () => {
      throw new Error("blocked");
    };
    blocked.setItem = () => {
      throw new Error("blocked");
    };
    vi.stubGlobal("localStorage", blocked);
    expect(loadMarketing()).toBe(true);
    expect(() => saveMarketing(false)).not.toThrow();
  });
});
