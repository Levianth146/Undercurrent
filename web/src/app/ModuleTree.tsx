import { MODULES, type ModuleId } from "./moduleRegistry";
import { t } from "../i18n";
import type { Lang } from "../state/prefs";

const GROUPS: { headerKey: string; ids: ModuleId[] }[] = [
  { headerKey: "nav.group.monitor", ids: ["overview", "foreign", "book", "dq"] },
  { headerKey: "nav.group.execution", ids: ["pretrade", "blotter"] },
  { headerKey: "nav.group.risk", ids: ["portfolio", "batch"] },
  { headerKey: "nav.group.docs", ids: ["method"] },
];

export function ModuleTree({
  lang,
  active,
  onOpen,
}: {
  lang: Lang;
  active: ModuleId;
  onOpen: (id: ModuleId) => void;
}) {
  return (
    <nav className="uc-module-tree" data-testid="module-tree">
      {GROUPS.map((g) => (
        <div key={g.headerKey}>
          <div className="uc-module-tree-group">{t(lang, g.headerKey)}</div>
          <ul>
            {g.ids.map((id) => {
              const m = MODULES.find((x) => x.id === id);
              if (!m) return null;
              return (
                <li key={id}>
                  <button
                    type="button"
                    onClick={() => onOpen(id)}
                    data-testid={`nav-${id}`}
                    data-active={active === id ? "1" : "0"}
                  >
                    {t(lang, m.navKey)}
                  </button>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </nav>
  );
}
