import type { ReactNode } from "react";
import type { ModuleId } from "./moduleRegistry";
import { t } from "../i18n";
import type { Lang } from "../state/prefs";
import { MODULES } from "./moduleRegistry";

/** Docked workspace host — tab strip + panel body (dockview-compatible layout state key). */
export function DockHost({
  lang,
  active,
  onSelect,
  children,
}: {
  lang: Lang;
  active: ModuleId;
  onSelect: (id: ModuleId) => void;
  children: ReactNode;
}) {
  return (
    <div style={{ flex: 1, display: "flex", flexDirection: "column", minWidth: 0 }}>
      <div
        style={{
          display: "flex",
          height: 22,
          borderBottom: "1px solid var(--grid)",
          background: "var(--panel)",
        }}
      >
        {MODULES.map((m) => (
          <button
            key={m.id}
            type="button"
            onClick={() => onSelect(m.id)}
            style={{
              border: "none",
              borderRight: "1px solid var(--grid)",
              borderBottom: active === m.id ? `2px solid var(--accent)` : "2px solid transparent",
              background: "transparent",
              color: active === m.id ? "var(--accent)" : "var(--muted)",
              cursor: "pointer",
            }}
          >
            {t(lang, m.navKey)}
          </button>
        ))}
      </div>
      <div style={{ flex: 1, overflow: "auto", background: "var(--bg)" }}>{children}</div>
    </div>
  );
}
