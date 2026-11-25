import type { ModuleId } from "./moduleRegistry";
import { MODULES } from "./moduleRegistry";
import {
  DEFAULT_WORKSPACE,
  type WorkspaceId,
  WORKSPACES,
  workspaceHasModule,
} from "./workspaces";

export type AppRoute =
  | { kind: "landing" }
  | {
      kind: "console";
      workspace: WorkspaceId;
      module: ModuleId;
      orderId?: string;
      symbol?: string;
    };

const WS_IDS = new Set(WORKSPACES.map((w) => w.id));
const MOD_IDS = new Set(MODULES.map((m) => m.id));

function isWorkspace(s: string): s is WorkspaceId {
  return WS_IDS.has(s as WorkspaceId);
}

function isModule(s: string): s is ModuleId {
  return MOD_IDS.has(s as ModuleId);
}

/** Parse browser pathname into landing or /app console route. */
export function parsePath(pathname: string): AppRoute {
  const path = pathname.replace(/\/+$/, "") || "/";
  if (path === "/") return { kind: "landing" };
  if (!path.startsWith("/app")) return { kind: "landing" };

  const parts = path.split("/").filter(Boolean); // ["app", ...]
  if (parts.length === 1) {
    return { kind: "console", workspace: "front", module: "overview" };
  }
  if (parts[1] === "order" && parts[2]) {
    return {
      kind: "console",
      workspace: "back",
      module: "blotter",
      orderId: parts[2],
    };
  }
  if (parts[1] === "symbol" && parts[2]) {
    const sym = parts[2].toUpperCase();
    return {
      kind: "console",
      workspace: "front",
      module: "foreign",
      symbol: sym,
    };
  }
  const ws = parts[1];
  const mid = parts[2];
  if (isWorkspace(ws) && mid && isModule(mid) && workspaceHasModule(ws, mid)) {
    return { kind: "console", workspace: ws, module: mid };
  }
  if (isWorkspace(ws)) {
    const first = WORKSPACES.find((w) => w.id === ws)?.modules[0] ?? "overview";
    return { kind: "console", workspace: ws, module: first };
  }
  if (isModule(ws)) {
    const workspace = DEFAULT_WORKSPACE[ws];
    return { kind: "console", workspace, module: ws };
  }
  return { kind: "console", workspace: "front", module: "overview" };
}

export function consolePath(
  workspace: WorkspaceId,
  module: ModuleId,
  extra?: { orderId?: string; symbol?: string },
): string {
  if (extra?.orderId) return `/app/order/${extra.orderId}`;
  if (extra?.symbol) return `/app/symbol/${encodeURIComponent(extra.symbol)}`;
  return `/app/${workspace}/${module}`;
}

export function navigate(to: string, replace = false): void {
  if (replace) window.history.replaceState(null, "", to);
  else window.history.pushState(null, "", to);
  window.dispatchEvent(new PopStateEvent("popstate"));
}
