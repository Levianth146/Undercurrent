import type { ReactNode } from "react";
import { MODULES, type ModuleId } from "./moduleRegistry";
import { t } from "../i18n";
import type { Lang } from "../state/prefs";

const navKey = (id: ModuleId): string =>
  MODULES.find((m) => m.id === id)?.navKey ?? `nav.${id}`;

/** Dock shows only panels the user opened — left tree is the navigator (no full-module strip). */
export function DockHost({
  lang,
  open,
  active,
  onFocus,
  onClose,
  renderPanel,
}: {
  lang: Lang;
  open: ModuleId[];
  active: ModuleId;
  onFocus: (id: ModuleId) => void;
  onClose: (id: ModuleId) => void;
  renderPanel: (id: ModuleId) => ReactNode;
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
        data-testid="dock-tabs"
      >
        {open.map((id) => (
          <div
            key={id}
            style={{
              display: "flex",
              alignItems: "center",
              borderRight: "1px solid var(--grid)",
              borderBottom: active === id ? `2px solid var(--accent)` : "2px solid transparent",
            }}
          >
            <button
              type="button"
              onClick={() => onFocus(id)}
              data-testid={`dock-tab-${id}`}
              style={{
                border: "none",
                background: "transparent",
                color: active === id ? "var(--accent)" : "var(--muted)",
                cursor: "pointer",
                height: 22,
              }}
            >
              {t(lang, navKey(id))}
            </button>
            {open.length > 1 ? (
              <button
                type="button"
                aria-label="close"
                onClick={() => onClose(id)}
                style={{
                  border: "none",
                  background: "transparent",
                  color: "var(--muted)",
                  width: 18,
                }}
              >
                ×
              </button>
            ) : null}
          </div>
        ))}
      </div>
      <div style={{ flex: 1, display: "flex", minHeight: 0, background: "var(--bg)" }}>
        {open.map((id, i) => (
          <div
            key={id}
            style={{
              flex: 1,
              minWidth: 0,
              overflow: "auto",
              borderLeft: i > 0 ? "1px solid var(--grid)" : undefined,
              outline: active === id ? `1px solid var(--accent)` : undefined,
              outlineOffset: -1,
            }}
            onClick={() => onFocus(id)}
          >
            {renderPanel(id)}
          </div>
        ))}
      </div>
    </div>
  );
}
