/** Public read-only mode, as reported by the API (GET /v1/mode). */
import { useQuery } from "@tanstack/react-query";
import { apiGet } from "../api/client";
import { MODULES, type ModuleId } from "../app/moduleRegistry";
import { DEFAULT_WORKSPACE, WORKSPACES } from "../app/workspaces";

export type AppMode = {
  /** The API has answered. */
  known: boolean;
  /**
   * True until the API says otherwise, so write buttons and Ops never flash on the
   * public site, and stay hidden if the mode cannot be read.
   */
  publicReadonly: boolean;
};

export function useAppMode(): AppMode {
  const q = useQuery({
    queryKey: ["app-mode"],
    queryFn: () => apiGet<{ public_readonly: boolean }>("/mode"),
    staleTime: Infinity,
  });
  const flag = q.data?.body.data?.public_readonly;
  return { known: flag !== undefined, publicReadonly: flag !== false };
}

const OPS = "ops";

export function moduleHidden(id: ModuleId, publicReadonly: boolean): boolean {
  return publicReadonly && DEFAULT_WORKSPACE[id] === OPS;
}

export function visibleWorkspaces(publicReadonly: boolean): typeof WORKSPACES {
  return publicReadonly ? WORKSPACES.filter((w) => w.id !== OPS) : WORKSPACES;
}

export function visibleModules(publicReadonly: boolean): typeof MODULES {
  return MODULES.filter((m) => !moduleHidden(m.id, publicReadonly));
}
