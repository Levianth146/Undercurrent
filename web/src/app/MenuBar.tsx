import { useCallback, useEffect, useId, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { EChartsType } from "echarts";
import { apiGet } from "../api/client";
import { exportChartPng } from "../charts/ucChart";
import { t } from "../i18n";
import type { Lang } from "../state/prefs";
import type { ThemeId } from "../theme/applyTheme";
import { applyTheme } from "../theme/applyTheme";
import type { ModuleId } from "./moduleRegistry";

type SessionRow = { session_date?: string; complete?: boolean; quality?: string };

function MenuDrop({
  lang,
  labelKey,
  items,
}: {
  lang: Lang;
  labelKey: string;
  items: { id: string; label: string; onSelect: () => void }[];
}) {
  const [open, setOpen] = useState(false);
  const [focusIdx, setFocusIdx] = useState(0);
  const rootRef = useRef<HTMLDivElement>(null);
  const btnId = useId();
  const menuId = useId();

  const close = useCallback(() => setOpen(false), []);

  useEffect(() => {
    if (!open) return;
    const onDoc = (e: MouseEvent) => {
      if (!rootRef.current?.contains(e.target as Node)) close();
    };
    document.addEventListener("mousedown", onDoc);
    return () => document.removeEventListener("mousedown", onDoc);
  }, [open, close]);

  useEffect(() => {
    if (open) setFocusIdx(0);
  }, [open]);

  const onBtnKey = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown" || e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      setOpen(true);
    }
  };

  const onMenuKey = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") {
      e.preventDefault();
      close();
      rootRef.current?.querySelector("button")?.focus();
      return;
    }
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setFocusIdx((i) => Math.min(i + 1, items.length - 1));
    }
    if (e.key === "ArrowUp") {
      e.preventDefault();
      setFocusIdx((i) => Math.max(i - 1, 0));
    }
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      items[focusIdx]?.onSelect();
      close();
    }
  };

  return (
    <div className="uc-menu-drop" ref={rootRef}>
      <button
        type="button"
        className="uc-menu-drop-btn"
        id={btnId}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={menuId}
        onClick={() => setOpen((v) => !v)}
        onKeyDown={onBtnKey}
      >
        {t(lang, labelKey)}
      </button>
      {open ? (
        <ul
          id={menuId}
          className="uc-menu-drop-panel"
          role="menu"
          aria-labelledby={btnId}
          onKeyDown={onMenuKey}
        >
          {items.map((it, i) => (
            <li key={it.id} role="none">
              <button
                type="button"
                role="menuitem"
                tabIndex={i === focusIdx ? 0 : -1}
                ref={(el) => {
                  if (i === focusIdx) el?.focus();
                }}
                onClick={() => {
                  it.onSelect();
                  close();
                }}
              >
                {it.label}
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

function promptSymbol(lang: Lang): string | null {
  const raw = window.prompt(t(lang, "col.symbol"));
  if (!raw) return null;
  const sym = raw.trim().toUpperCase();
  return sym.length ? sym : null;
}

export function MenuBar({
  lang,
  theme,
  onLang,
  onTheme,
  onRefresh,
  refreshKey,
  date,
  activeModule,
  onSelectDate,
  onOpenModule,
  onOpenSymbol,
  onHome,
  onCommandPalette,
}: {
  lang: Lang;
  theme: ThemeId;
  onLang: (l: Lang) => void;
  onTheme: (t: ThemeId) => void;
  onRefresh: () => void;
  refreshKey: number;
  date: string;
  activeModule: ModuleId;
  onSelectDate: (d: string) => void;
  onOpenModule: (id: ModuleId) => void;
  onOpenSymbol: (module: "foreign" | "book", symbol: string) => void;
  onHome?: () => void;
  onCommandPalette?: () => void;
}) {
  const sessions = useQuery({
    queryKey: ["menu-sessions", refreshKey],
    queryFn: () => apiGet<SessionRow[] | { items?: SessionRow[] }>("/sessions?limit=30"),
  });
  const raw = sessions.data?.body.data;
  const sessRows: SessionRow[] = Array.isArray(raw)
    ? raw
    : ((raw as { items?: SessionRow[] })?.items ?? []);

  const sessionItems = sessRows
    .filter((s) => s.session_date)
    .slice(0, 12)
    .map((s) => ({
      id: s.session_date!,
      label: `${s.session_date}${s.quality ? ` · ${s.quality}` : ""}`,
      onSelect: () => onSelectDate(s.session_date!),
    }));

  const latestComplete = sessRows.find((s) => s.complete && s.session_date)?.session_date;

  const exportActiveChart = () => {
    const panel = document.querySelector(`[data-testid="dock-panel-${activeModule}"]`);
    const dom = panel?.querySelector('[data-uc-echarts="1"]') as
      | (HTMLElement & { __ucEcharts?: EChartsType })
      | null;
    const chart = dom?.__ucEcharts ?? null;
    exportChartPng(chart, `chart-${activeModule}-${date}`);
  };

  return (
    <header className="uc-menu-bar" data-testid="menu-bar">
      <button
        type="button"
        className="uc-wordmark"
        data-testid="wordmark"
        translate="no"
        onClick={() => onHome?.()}
        title={t(lang, "app.title")}
      >
        {t(lang, "app.title")}
      </button>
      <MenuDrop
        lang={lang}
        labelKey="menu.session"
        items={[
          ...sessionItems,
          ...(latestComplete
            ? [
                {
                  id: "latest-complete",
                  label: t(lang, "menu.latestComplete"),
                  onSelect: () => onSelectDate(latestComplete),
                },
              ]
            : []),
          {
            id: "dq",
            label: t(lang, "menu.openDq"),
            onSelect: () => onOpenModule("dq"),
          },
        ]}
      />
      <MenuDrop
        lang={lang}
        labelKey="menu.market"
        items={[
          {
            id: "sym-foreign",
            label: t(lang, "menu.openSymbolForeign"),
            onSelect: () => {
              const sym = promptSymbol(lang);
              if (sym) onOpenSymbol("foreign", sym);
            },
          },
          {
            id: "sym-book",
            label: t(lang, "menu.openSymbolBook"),
            onSelect: () => {
              const sym = promptSymbol(lang);
              if (sym) onOpenSymbol("book", sym);
            },
          },
        ]}
      />
      <MenuDrop
        lang={lang}
        labelKey="menu.trade"
        items={[
          {
            id: "pretrade",
            label: t(lang, "menu.newPretrade"),
            onSelect: () => onOpenModule("pretrade"),
          },
          {
            id: "blotter",
            label: t(lang, "menu.openBlotter"),
            onSelect: () => onOpenModule("blotter"),
          },
        ]}
      />
      <MenuDrop
        lang={lang}
        labelKey="menu.risk"
        items={[
          {
            id: "portfolio",
            label: t(lang, "menu.openPortfolio"),
            onSelect: () => onOpenModule("portfolio"),
          },
          {
            id: "limits",
            label: t(lang, "menu.openLimits"),
            onSelect: () => onOpenModule("pretrade"),
          },
        ]}
      />
      <MenuDrop
        lang={lang}
        labelKey="menu.report"
        items={[
          {
            id: "export-png",
            label: t(lang, "menu.exportChart"),
            onSelect: exportActiveChart,
          },
          {
            id: "method",
            label: t(lang, "menu.openMethod"),
            onSelect: () => onOpenModule("method"),
          },
        ]}
      />
      <span style={{ flex: 1 }} />
      <button
        type="button"
        onClick={() => onCommandPalette?.()}
        data-testid="menu-cmdk"
        title={t(lang, "cmdk.hint")}
      >
        {t(lang, "menu.cmdk")}
      </button>
      <button type="button" onClick={onRefresh} data-testid="menu-refresh">
        {t(lang, "menu.refresh")}
      </button>
      <label>
        {t(lang, "menu.theme")}{" "}
        <select
          value={theme}
          onChange={(e) => {
            const th = e.target.value as ThemeId;
            applyTheme(th);
            onTheme(th);
          }}
          aria-label={t(lang, "menu.theme")}
          data-testid="theme-select"
        >
          <option value="classic">{t(lang, "theme.classic")}</option>
          <option value="desk">{t(lang, "theme.desk")}</option>
        </select>
      </label>
      <label>
        {t(lang, "menu.lang")}{" "}
        <select
          value={lang}
          onChange={(e) => onLang(e.target.value as Lang)}
          aria-label={t(lang, "menu.lang")}
          data-testid="lang-select"
        >
          <option value="vi">{t(lang, "lang.vi")}</option>
          <option value="en">{t(lang, "lang.en")}</option>
        </select>
      </label>
    </header>
  );
}