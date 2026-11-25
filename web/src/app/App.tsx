import { useCallback, useMemo, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { MenuBar } from "./MenuBar";
import { ModuleTree } from "./ModuleTree";
import { DockHost } from "./DockHost";
import { StatusBar } from "./StatusBar";
import type { ModuleId } from "./moduleRegistry";
import { loadPrefs, savePrefs, type Lang } from "../state/prefs";
import type { ThemeId } from "../theme/applyTheme";
import { loadSharedContext, saveSharedContext } from "../state/sharedContext";
import { loadPins, savePins, effectiveContext } from "../state/pins";
import { FIXED_SLOTS, snapSlot } from "../state/slot";
import { t } from "../i18n";
import { OverviewPanel } from "../modules/overview/OverviewPanel";
import { ForeignPanel } from "../modules/foreign/ForeignPanel";
import { BookPanel } from "../modules/book/BookPanel";
import { PretradePanel } from "../modules/pretrade/PretradePanel";
import { BlotterPanel } from "../modules/blotter/BlotterPanel";
import { PortfolioPanel } from "../modules/portfolio/PortfolioPanel";
import { BatchEvalPanel } from "../modules/batchEval/BatchEvalPanel";
import { MethodPanel } from "../modules/method/MethodPanel";
import { DqPanel } from "../modules/dq/DqPanel";

const START_OPEN: ModuleId[] = ["overview"];

export function App() {
  const qc = useQueryClient();
  const initial = useMemo(() => loadPrefs(), []);
  const [lang, setLang] = useState<Lang>(initial.lang);
  const [theme, setTheme] = useState<ThemeId>(initial.theme);
  const [ctx, setCtx] = useState(() => loadSharedContext());
  const [active, setActive] = useState<ModuleId>("overview");
  const [open, setOpen] = useState<ModuleId[]>(() => [...START_OPEN]);
  const [refreshKey, setRefreshKey] = useState(0);
  const [pins, setPins] = useState(() => loadPins());
  const [focusSymbol, setFocusSymbol] = useState<string | undefined>(undefined);
  const eff = effectiveContext(ctx, pins[active]);

  const onLang = useCallback(
    (l: Lang) => {
      setLang(l);
      savePrefs({ lang: l, theme });
      document.documentElement.lang = l;
    },
    [theme],
  );

  const onTheme = useCallback(
    (th: ThemeId) => {
      setTheme(th);
      savePrefs({ lang, theme: th });
    },
    [lang],
  );

  const onRefresh = useCallback(() => {
    setRefreshKey((k) => k + 1);
    void qc.invalidateQueries();
  }, [qc]);

  const setSlot = (raw: string) => {
    const slot = snapSlot(raw);
    if (pins[active]?.pinned) {
      const nextPins = {
        ...pins,
        [active]: { ...pins[active], pinned: true, date: eff.date, slot },
      };
      setPins(nextPins);
      savePins(nextPins);
      return;
    }
    const next = { ...ctx, slot };
    setCtx(next);
    saveSharedContext(next);
  };

  const setDate = (date: string) => {
    if (pins[active]?.pinned) return;
    const next = { ...ctx, date };
    setCtx(next);
    saveSharedContext(next);
  };

  const togglePin = () => {
    const cur = pins[active];
    const nextPins = {
      ...pins,
      [active]: cur?.pinned
        ? { pinned: false }
        : { pinned: true, date: ctx.date, slot: ctx.slot },
    };
    setPins(nextPins);
    savePins(nextPins);
  };

  const openModule = (id: ModuleId) => {
    setActive(id);
    // One module per dock by default so AG Grid headers fit at 1440px.
    // Multi-pane: use menu / pin or reopen alongside later if needed.
    setOpen([id]);
  };

  const onOpenSymbol = (module: "foreign" | "book", symbol: string) => {
    const next = { ...ctx, symbol };
    setCtx(next);
    saveSharedContext(next);
    setFocusSymbol(symbol);
    openModule(module);
  };

  const closeModule = (id: ModuleId) => {
    setOpen((prev) => {
      if (prev.length <= 1) return prev;
      const next = prev.filter((x) => x !== id);
      if (active === id) setActive(next[0]!);
      return next;
    });
  };

  const renderPanel = (id: ModuleId) => {
    const panelCtx = effectiveContext(ctx, pins[id]);
    switch (id) {
      case "overview":
        return (
          <OverviewPanel
            lang={lang}
            date={panelCtx.date}
            slot={panelCtx.slot}
            refreshKey={refreshKey}
            onSelectDate={setDate}
            onOpenDq={() => openModule("dq")}
          />
        );
      case "dq":
        return (
          <DqPanel lang={lang} date={panelCtx.date} refreshKey={refreshKey} />
        );
      case "foreign":
        return (
          <ForeignPanel
            lang={lang}
            date={panelCtx.date}
            slot={panelCtx.slot}
            onSlot={setSlot}
            refreshKey={refreshKey}
            focusSymbol={focusSymbol}
          />
        );
      case "book":
        return (
          <BookPanel
            lang={lang}
            date={panelCtx.date}
            slot={panelCtx.slot}
            refreshKey={refreshKey}
            focusSymbol={focusSymbol}
          />
        );
      case "pretrade":
        return <PretradePanel lang={lang} date={panelCtx.date} slot={panelCtx.slot} />;
      case "blotter":
        return <BlotterPanel lang={lang} refreshKey={refreshKey} />;
      case "portfolio":
        return (
          <PortfolioPanel
            lang={lang}
            date={panelCtx.date}
            slot={panelCtx.slot}
            refreshKey={refreshKey}
          />
        );
      case "batch":
        return <BatchEvalPanel lang={lang} refreshKey={refreshKey} />;
      case "method":
        return <MethodPanel lang={lang} />;
      default:
        return null;
    }
  };

  return (
    <div className="uc-app-shell">
      <MenuBar
        lang={lang}
        theme={theme}
        onLang={onLang}
        onTheme={onTheme}
        onRefresh={onRefresh}
        refreshKey={refreshKey}
        date={eff.date}
        activeModule={active}
        onSelectDate={setDate}
        onOpenModule={openModule}
        onOpenSymbol={onOpenSymbol}
      />
      <div className="uc-app-workspace">
        <ModuleTree
          lang={lang}
          active={active}
          onOpen={openModule}
          date={eff.date}
          refreshKey={refreshKey}
        />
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
          <div
            style={{
              height: 22,
              flex: "0 0 auto",
              padding: "0 8px",
              display: "flex",
              alignItems: "center",
              gap: 8,
              borderBottom: "1px solid var(--grid)",
              background: "var(--panel)",
            }}
          >
            <label>
              {t(lang, "context.date")}{" "}
              <input
                value={eff.date}
                onChange={(e) => setDate(e.target.value)}
                style={{ width: 110, fontFamily: "var(--font-mono)" }}
                data-testid="context-date"
              />
            </label>
            <label>
              {t(lang, "context.slot")}{" "}
              <select
                value={snapSlot(eff.slot)}
                onChange={(e) => setSlot(e.target.value)}
                style={{ width: 72, fontFamily: "var(--font-mono)" }}
                data-testid="context-slot"
              >
                {FIXED_SLOTS.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            </label>
            <button type="button" onClick={togglePin} data-testid="pin-toggle">
              {pins[active]?.pinned ? t(lang, "pin.unpin") : t(lang, "pin.pin")}
            </button>
          </div>
          <DockHost
            lang={lang}
            open={open}
            active={active}
            onFocus={setActive}
            onClose={closeModule}
            renderPanel={renderPanel}
          />
        </div>
      </div>
      <StatusBar lang={lang} date={eff.date} refreshKey={refreshKey} />
    </div>
  );
}
