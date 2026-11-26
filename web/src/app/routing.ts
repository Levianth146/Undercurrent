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
      date?: string;
    };

const WS_IDS = new Set(WORKSPACES.map((w) => w.id));
const MOD_IDS = new Set(MODULES.map((m) => m.id));

function isWorkspace(s: string): s is WorkspaceId {
  return WS_IDS.has(s as WorkspaceId);
}

function isModule(s: string): s is ModuleId {
  return MOD_IDS.has(s as ModuleId);
}

/**
 * Parse browser pathname (+ search) into landing or /app console route.
 * The focused order rides along as `?order=:id` on any workspace/module;
 * `/app/order/:id` is a deep-link alias for Back → blotter. Landing examples
 * add `?date=YYYY-MM-DD` and `?symbol=XXX`.
 */
export function parsePath(pathname: string, search = ""): AppRoute {
  const path = pathname.replace(/\/+$/, "") || "/";
  if (path === "/") return { kind: "landing" };
  if (!path.startsWith("/app")) return { kind: "landing" };

  const qs = new URLSearchParams(search);
  const qOrder = qs.get("order") || undefined;
  const qSymbol = qs.get("symbol")?.toUpperCase() || undefined;
  const rawDate = qs.get("date") || "";
  const qDate = /^\d{4}-\d{2}-\d{2}$/.test(rawDate) ? rawDate : undefined;
  const withOrder = (r: Extract<AppRoute, { kind: "console" }>): AppRoute => {
    const out = { ...r };
    if (qOrder && !out.orderId) out.orderId = qOrder;
    if (qSymbol && !out.symbol) out.symbol = qSymbol;
    if (qDate) out.date = qDate;
    return out;
  };

  const parts = path.split("/").filter(Boolean); // ["app", ...]
  if (parts.length === 1) {
    return withOrder({ kind: "console", workspace: "front", module: "overview" });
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
    return withOrder({
      kind: "console",
      workspace: "front",
      module: "foreign",
      symbol: sym,
    });
  }
  const ws = parts[1];
  const mid = parts[2];
  if (isWorkspace(ws) && mid && isModule(mid) && workspaceHasModule(ws, mid)) {
    return withOrder({ kind: "console", workspace: ws, module: mid });
  }
  if (isWorkspace(ws)) {
    const first = WORKSPACES.find((w) => w.id === ws)?.modules[0] ?? "overview";
    return withOrder({ kind: "console", workspace: ws, module: first });
  }
  if (isModule(ws)) {
    const workspace = DEFAULT_WORKSPACE[ws];
    return withOrder({ kind: "console", workspace, module: ws });
  }
  return withOrder({ kind: "console", workspace: "front", module: "overview" });
}

export function consolePath(
  workspace: WorkspaceId,
  module: ModuleId,
  extra?: { orderId?: string | null; symbol?: string },
): string {
  const qs = extra?.orderId ? `?order=${encodeURIComponent(extra.orderId)}` : "";
  if (extra?.symbol) return `/app/symbol/${encodeURIComponent(extra.symbol)}${qs}`;
  return `/app/${workspace}/${module}${qs}`;
}

export function navigate(to: string, replace = false): void {
  if (replace) window.history.replaceState(null, "", to);
  else window.history.pushState(null, "", to);
  window.dispatchEvent(new PopStateEvent("popstate"));
}
