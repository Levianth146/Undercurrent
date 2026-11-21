import { useQuery } from "@tanstack/react-query";
import { MODULES, type ModuleId } from "./moduleRegistry";
import { t } from "../i18n";
import type { Lang } from "../state/prefs";
import { apiGet } from "../api/client";
import { QualityTag } from "../components/QualityTag";

const GROUPS: { headerKey: string; ids: ModuleId[] }[] = [
  { headerKey: "nav.group.monitor", ids: ["overview", "foreign", "book", "dq"] },
  { headerKey: "nav.group.execution", ids: ["pretrade", "blotter"] },
  { headerKey: "nav.group.risk", ids: ["portfolio", "batch"] },
  { headerKey: "nav.group.docs", ids: ["method"] },
];

/** Module code badges: A foreign, B book, C pretrade/blotter. */
const MODULE_CODE: Partial<Record<ModuleId, string>> = {
  foreign: "A",
  book: "B",
  pretrade: "C",
  blotter: "C",
};

export function ModuleTree({
  lang,
  active,
  onOpen,
  date,
  refreshKey,
}: {
  lang: Lang;
  active: ModuleId;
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
  const sessions = useQuery({
    queryKey: ["nav-sessions", refreshKey],
    queryFn: () =>
      apiGet<
        | { session_date?: string; quality?: string }[]
        | { items?: { session_date?: string; quality?: string }[] }
      >("/sessions"),
  });
  const health = useQuery({
    queryKey: ["nav-health", refreshKey],
    queryFn: () =>
      apiGet<{ engine_config_hash?: string; quality?: string }>("/health"),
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

  const sessRaw = sessions.data?.body.data;
  const sessRows = Array.isArray(sessRaw)
    ? sessRaw
    : ((sessRaw as { items?: { session_date?: string; quality?: string }[] })?.items ||
      []);
  const today =
    sessRows.find((s) => s.session_date === date) || sessRows[0] || null;
  const hBody = health.data?.body;
  const cfg = String(
    (hBody?.data as { engine_config_hash?: string } | undefined)?.engine_config_hash ||
      hBody?.engine_config_hash ||
      "",
  ).slice(0, 8);

  return (
    <nav className="uc-module-tree" data-testid="module-tree">
      <div className="uc-module-tree-body">
        {GROUPS.map((g) => (
          <div key={g.headerKey}>
            <div className="uc-module-tree-group">{t(lang, g.headerKey)}</div>
            <ul>
              {g.ids.map((id) => {
                const m = MODULES.find((x) => x.id === id);
                if (!m) return null;
                const badge = badgeFor(id);
                return (
                  <li key={id}>
                    <button
                      type="button"
                      onClick={() => onOpen(id)}
                      data-testid={`nav-${id}`}
                      data-active={active === id ? "1" : "0"}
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
        ))}
      </div>
      <div className="uc-module-tree-footer" data-testid="module-tree-footer">
        <div>
          {date}{" "}
          {today?.quality ? <QualityTag quality={today.quality} /> : null}
        </div>
        <div>cfg {cfg || "—"}</div>
      </div>
    </nav>
  );
}
