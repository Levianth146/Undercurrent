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
    <div
      style={{
        flex: 1,
        display: "flex",
        flexDirection: "column",
        minWidth: 0,
        minHeight: 0,
        overflow: "hidden",
      }}
    >
      {/* One open panel needs no tab strip: its title strip already names it. */}
      <div className="uc-dock-tabs" data-testid="dock-tabs" hidden={open.length < 2}>
        {open.map((id) => (
          <div key={id} className="uc-dock-tab" data-active={active === id ? "1" : "0"}>
            <button
              type="button"
              onClick={() => onFocus(id)}
              data-testid={`dock-tab-${id}`}
              title={t(lang, `${navKey(id)}.full`) !== `${navKey(id)}.full`
                ? t(lang, `${navKey(id)}.full`)
                : t(lang, navKey(id))}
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
                  cursor: "pointer",
                }}
              >
                ×
              </button>
            ) : null}
          </div>
        ))}
      </div>
      <div
        style={{
          flex: 1,
          display: "flex",
          minHeight: 0,
          background: "var(--bg)",
          gap: 0,
          overflow: "hidden",
        }}
        data-testid="dock-body"
      >
        {open.map((id, i) => (
          <div
            key={id}
            className="uc-dock-panel"
            data-testid={`dock-panel-${id}`}
            style={{
              flex: 1,
              minWidth: 0,
              minHeight: 0,
              /* overflow set by .uc-dock-panel — only scroll container */
              display: "flex",
              flexDirection: "column",
              borderLeft: i > 0 ? "1px solid var(--grid)" : undefined,
              outline: open.length > 1 && active === id ? "1px solid var(--accent)" : undefined,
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
