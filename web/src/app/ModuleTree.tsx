import { MODULES, type ModuleId } from "./moduleRegistry";
import { t } from "../i18n";
import type { Lang } from "../state/prefs";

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
    <nav
      style={{
        width: 200,
        borderRight: "1px solid var(--grid)",
        background: "var(--panel)",
        overflow: "auto",
      }}
      data-testid="module-tree"
    >
      <ul style={{ listStyle: "none", margin: 0, padding: 0 }}>
        {MODULES.map((m) => (
          <li key={m.id}>
            <button
              type="button"
              onClick={() => onOpen(m.id)}
              data-testid={`nav-${m.id}`}
              style={{
                width: "100%",
                textAlign: "left",
                border: "none",
                borderBottom: "1px solid var(--grid)",
                background: active === m.id ? "var(--bg)" : "transparent",
                color: active === m.id ? "var(--accent)" : "var(--text)",
                height: 22,
                cursor: "pointer",
              }}
            >
              {t(lang, m.navKey)}
            </button>
          </li>
        ))}
      </ul>
    </nav>
  );
}
