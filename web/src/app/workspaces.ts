import type { ModuleId } from "./moduleRegistry";

/** B1 information architecture — Front | Back | Risk | Ops. */
export type WorkspaceId = "front" | "back" | "risk" | "ops";

export const WORKSPACES: {
  id: WorkspaceId;
  navKey: string;
  modules: ModuleId[];
}[] = [
  {
    id: "front",
    navKey: "ws.front",
    // Market structure + pre-trade (C) — the three product answers at a glance.
    modules: ["overview", "foreign", "book", "pretrade"],
  },
  {
    id: "back",
    navKey: "ws.back",
    // Execution book, portfolio ledger, batch TCA eval.
    modules: ["blotter", "portfolio", "batch"],
  },
  {
    id: "risk",
    navKey: "ws.risk",
    // Risk overview (limits, pre-trade rejects, A/B on holdings, cash/T+2) + A/B detail.
    modules: ["riskOverview", "foreign", "book"],
  },
  {
    id: "ops",
    navKey: "ws.ops",
    modules: ["dq", "pipeline", "method"],
  },
];

/** Default workspace when jumping to a module (command palette / deep link). */
export const DEFAULT_WORKSPACE: Record<ModuleId, WorkspaceId> = {
  overview: "front",
  foreign: "front",
  book: "front",
  pretrade: "front",
  blotter: "back",
  portfolio: "back",
  batch: "back",
  riskOverview: "risk",
  dq: "ops",
  pipeline: "ops",
  method: "ops",
};

export function workspaceHasModule(ws: WorkspaceId, mid: ModuleId): boolean {
  return WORKSPACES.find((w) => w.id === ws)?.modules.includes(mid) ?? false;
}

export function modulesFor(ws: WorkspaceId): ModuleId[] {
  return WORKSPACES.find((w) => w.id === ws)?.modules ?? [];
}
