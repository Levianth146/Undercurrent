import { useQuery } from "@tanstack/react-query";
import { MODULES, type ModuleId } from "./moduleRegistry";
import { modulesFor, WORKSPACES, type WorkspaceId } from "./workspaces";
import { t } from "../i18n";
import type { Lang } from "../state/prefs";
import { apiGet } from "../api/client";

const MODULE_CODE: Partial<Record<ModuleId, string>> = {
  foreign: "A",
  book: "B",
  pretrade: "C",
  blotter: "C",
};

export function WorkspaceNav({
  lang,
  workspace,
  active,
  onWorkspace,
  onOpen,
  date,
  refreshKey,
}: {
  lang: Lang;
  workspace: WorkspaceId;
  active: ModuleId;
  onWorkspace: (ws: WorkspaceId) => void;
  onOpen: (id: ModuleId) => void;
  date: string;
  refreshKey: number;
}) {
  const foreign = useQuery({
    queryKey: ["nav-foreign-count", date, refreshKey],
    queryFn: () =>
      apiGet<{ ranking?: { open_alerts?: unknown[] }[] } | { open_alerts?: unknown[] }[]>(
        `/foreign/${date}?at=10:30`,
      ),
  });
  const book = useQuery({
    queryKey: ["nav-book-count", date, refreshKey],
    queryFn: () =>
      apiGet<{ events?: { kind?: string }[]; day_pull_count?: number }>(
        `/book/${date}?at=10:30`,
      ),
  });
  const orders = useQuery({
    queryKey: ["nav-orders-count", refreshKey],
    queryFn: () => apiGet<{ items?: unknown[] } | unknown[]>("/sim/orders"),
  });

  const alertCount = (() => {
    const raw = foreign.data?.body.data;
    const rows = Array.isArray(raw)
      ? raw
      : ((raw as { ranking?: { open_alerts?: unknown[] }[] } | undefined)?.ranking ||
        []);
    let n = 0;
    for (const r of rows) {
      n += (r.open_alerts || []).length;
    }
    return n;
  })();

  const pullCount = (() => {
    const d = book.data?.body.data;
    if (d?.day_pull_count != null) return Number(d.day_pull_count);
    const ev = d?.events || [];
    return ev.filter((e) => String(e.kind || "").toUpperCase() === "PULL").length;
  })();

  const orderCount = (() => {
    const raw = orders.data?.body.data;
    const items = Array.isArray(raw)
      ? raw
      : ((raw as { items?: unknown[] })?.items || []);
    return items.length;
  })();

  const badgeFor = (id: ModuleId): { code: string; count: number } | null => {
    const code = MODULE_CODE[id];
    if (!code) return null;
    if (id === "foreign") return { code, count: alertCount };
    if (id === "book") return { code, count: pullCount };
    if (id === "blotter") return { code, count: orderCount };
    if (id === "pretrade") return { code, count: 0 };
    return { code, count: 0 };
  };

  const mods = modulesFor(workspace);

  return (
    <nav className="uc-module-tree" data-testid="module-tree" data-workspace={workspace}>
      <div className="uc-workspace-switcher" data-testid="workspace-switcher" role="tablist">
        {WORKSPACES.map((w) => (
          <button
            key={w.id}
            type="button"
            role="tab"
            aria-selected={workspace === w.id}
            data-testid={`ws-${w.id}`}
            data-active={workspace === w.id ? "1" : "0"}
            onClick={() => onWorkspace(w.id)}
            title={t(lang, `${w.navKey}.full`) !== `${w.navKey}.full` ? t(lang, `${w.navKey}.full`) : t(lang, w.navKey)}
          >
            {t(lang, w.navKey)}
          </button>
        ))}
      </div>
      <div className="uc-module-tree-body">
        <ul>
          {mods.map((id) => {
            const m = MODULES.find((x) => x.id === id);
            if (!m) return null;
            const badge = badgeFor(id);
            return (
              <li key={`${workspace}-${id}`}>
                <button
                  type="button"
                  onClick={() => onOpen(id)}
                  data-testid={`nav-${id}`}
                  data-active={active === id ? "1" : "0"}
                  title={
                    t(lang, `${m.navKey}.full`) !== `${m.navKey}.full`
                      ? t(lang, `${m.navKey}.full`)
                      : t(lang, m.navKey)
                  }
                >
                  <span className="uc-nav-label">{t(lang, m.navKey)}</span>
                  {badge ? (
                    <span
                      className="uc-nav-badge"
                      data-zero={badge.count === 0 ? "1" : "0"}
                      title={`${badge.code}: ${badge.count}`}
                    >
                      {badge.code}
                      {badge.count > 0 ? ` · ${badge.count}` : ""}
                    </span>
                  ) : null}
                </button>
              </li>
            );
          })}
        </ul>
      </div>
    </nav>
  );
}
