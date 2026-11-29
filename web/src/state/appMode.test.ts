import { describe, expect, it } from "vitest";
import { moduleHidden, visibleModules, visibleWorkspaces } from "./appMode";
import { MODULES } from "../app/moduleRegistry";

describe("public mode navigation", () => {
  it("drops the Ops workspace and its modules", () => {
    expect(visibleWorkspaces(true).map((w) => w.id)).toEqual(["front", "back", "risk"]);
    const ids = visibleModules(true).map((m) => m.id);
    expect(ids).not.toContain("dq");
    expect(ids).not.toContain("pipeline");
    expect(ids).not.toContain("method");
    expect(ids).toContain("pretrade");
    for (const id of ["dq", "pipeline", "method"] as const) {
      expect(moduleHidden(id, true)).toBe(true);
    }
  });

  it("keeps everything locally", () => {
    expect(visibleWorkspaces(false).map((w) => w.id)).toEqual(["front", "back", "risk", "ops"]);
    expect(visibleModules(false)).toHaveLength(MODULES.length);
    expect(moduleHidden("pipeline", false)).toBe(false);
  });
});
