import { useCallback, useEffect, useMemo, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { MenuBar } from "./MenuBar";
import { WorkspaceNav } from "./WorkspaceNav";
import { DockHost } from "./DockHost";
import { StatusBar } from "./StatusBar";
import { ContextBar } from "./ContextBar";
import { LifecycleStrip, type LifecycleStep } from "./LifecycleStrip";
import { CommandPalette } from "./CommandPalette";
import { LandingPlaceholder } from "./LandingPlaceholder";
import type { ModuleId } from "./moduleRegistry";
import { loadPrefs, savePrefs, type Lang } from "../state/prefs";
import type { ThemeId } from "../theme/applyTheme";
import { loadSharedContext, saveSharedContext } from "../state/sharedContext";
import { loadPins, savePins, effectiveContext } from "../state/pins";
import { snapSlot } from "../state/slot";
import {
  consolePath,
  navigate,
  parsePath,
  type AppRoute,
} from "./routing";
import {
  DEFAULT_WORKSPACE,
  modulesFor,
  type WorkspaceId,
  workspaceHasModule,
} from "./workspaces";
import { OverviewPanel } from "../modules/overview/OverviewPanel";
import { ForeignPanel } from "../modules/foreign/ForeignPanel";
import { BookPanel } from "../modules/book/BookPanel";
import { PretradePanel } from "../modules/pretrade/PretradePanel";
import { BlotterPanel } from "../modules/blotter/BlotterPanel";
import { PortfolioPanel } from "../modules/portfolio/PortfolioPanel";
import { BatchEvalPanel } from "../modules/batchEval/BatchEvalPanel";
import { MethodPanel } from "../modules/method/MethodPanel";
import { DqPanel } from "../modules/dq/DqPanel";
import { PipelinePanel } from "../modules/pipeline/PipelinePanel";

function useRoute(): AppRoute {
  const [route, setRoute] = useState(() => parsePath(window.location.pathname));
  useEffect(() => {
    const onPop = () => setRoute(parsePath(window.location.pathname));
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);
  return route;
}

export function App() {
  const route = useRoute();
  const qc = useQueryClient();
  const initial = useMemo(() => loadPrefs(), []);
  const [lang, setLang] = useState<Lang>(initial.lang);
  const [theme, setTheme] = useState<ThemeId>(initial.theme);
  const [ctx, setCtx] = useState(() => loadSharedContext());
  const [workspace, setWorkspace] = useState<WorkspaceId>(() =>
    route.kind === "console" ? route.workspace : "front",
  );
  const [active, setActive] = useState<ModuleId>(() =>
    route.kind === "console" ? route.module : "overview",
  );
  const [open, setOpen] = useState<ModuleId[]>(() => [
    route.kind === "console" ? route.module : "overview",
  ]);
  const [refreshKey, setRefreshKey] = useState(0);
  const [pins, setPins] = useState(() => loadPins());
  const [focusSymbol, setFocusSymbol] = useState<string | undefined>(
    () => (route.kind === "console" ? route.symbol : undefined),
  );
  const [focusOrderId, setFocusOrderId] = useState<string | null>(
    () => (route.kind === "console" ? route.orderId ?? null : null),
  );
  const [cmdk, setCmdk] = useState(false);
  const eff = effectiveContext(ctx, pins[active]);

  // Sync route → state when URL changes (back/forward / deep link).
  useEffect(() => {
    if (route.kind !== "console") return;
    setWorkspace(route.workspace);
    setActive(route.module);
    setOpen([route.module]);
    if (route.symbol) setFocusSymbol(route.symbol);
    if (route.orderId) setFocusOrderId(route.orderId);
  }, [route]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCmdk(true);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const pushConsole = useCallback(
    (
      ws: WorkspaceId,
      mid: ModuleId,
      extra?: { orderId?: string; symbol?: string },
    ) => {
      navigate(consolePath(ws, mid, extra));
    },
    [],
  );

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

  const openModule = (id: ModuleId, ws?: WorkspaceId) => {
    const targetWs =
      ws && workspaceHasModule(ws, id)
        ? ws
        : workspaceHasModule(workspace, id)
          ? workspace
          : DEFAULT_WORKSPACE[id];
    setWorkspace(targetWs);
    setActive(id);
    setOpen([id]);
    // Keep /app/order/:id URL only while blotter is focused on that order.
    if (id === "blotter" && focusOrderId) {
      pushConsole(targetWs, id, { orderId: focusOrderId });
    } else {
      pushConsole(targetWs, id);
    }
  };

  const onWorkspace = (ws: WorkspaceId) => {
    const mods = modulesFor(ws);
    const mid = mods.includes(active) ? active : mods[0]!;
    setWorkspace(ws);
    setActive(mid);
    setOpen([mid]);
    pushConsole(ws, mid);
  };

  const onOpenSymbol = (module: "foreign" | "book", symbol: string) => {
    const next = { ...ctx, symbol };
    setCtx(next);
    saveSharedContext(next);
    setFocusSymbol(symbol);
    const ws = workspaceHasModule(workspace, module) ? workspace : "front";
    setWorkspace(ws);
    setActive(module);
    setOpen([module]);
    pushConsole(ws, module, { symbol });
  };

  const openOrder = (orderId: string) => {
    setFocusOrderId(orderId);
    setWorkspace("back");
    setActive("blotter");
    setOpen(["blotter"]);
    pushConsole("back", "blotter", { orderId });
  };

  const onLifecycleStep = (step: LifecycleStep) => {
    const mid = (step.module || "blotter") as ModuleId;
    const ws = DEFAULT_WORKSPACE[mid];
    setActive(mid);
    setOpen([mid]);
    setWorkspace(ws);
    if (focusOrderId) pushConsole(ws, mid, { orderId: focusOrderId });
    else pushConsole(ws, mid);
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
        return (
          <BlotterPanel
            lang={lang}
            refreshKey={refreshKey}
            focusOrderId={focusOrderId}
            onSelectOrder={(oid) => setFocusOrderId(oid)}
          />
        );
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
      case "pipeline":
        return <PipelinePanel lang={lang} refreshKey={refreshKey} />;
      default:
        return null;
    }
  };

  if (route.kind === "landing") {
    return <LandingPlaceholder lang={lang} />;
  }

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
        onHome={() => navigate("/")}
        onCommandPalette={() => setCmdk(true)}
      />
      <div className="uc-app-workspace">
        <WorkspaceNav
          lang={lang}
          workspace={workspace}
          active={active}
          onWorkspace={onWorkspace}
          onOpen={openModule}
          date={eff.date}
          refreshKey={refreshKey}
        />
        <div className="uc-app-main">
          <ContextBar
            lang={lang}
            date={eff.date}
            slot={eff.slot}
            pinned={!!pins[active]?.pinned}
            onDate={setDate}
            onSlot={setSlot}
            onTogglePin={togglePin}
            refreshKey={refreshKey}
          />
          <LifecycleStrip
            lang={lang}
            orderId={focusOrderId}
            refreshKey={refreshKey}
            onStep={onLifecycleStep}
          />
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
      <CommandPalette
        lang={lang}
        open={cmdk}
        onClose={() => setCmdk(false)}
        onModule={(id, ws) => openModule(id, ws)}
        onSymbol={(sym) => onOpenSymbol("foreign", sym)}
        onOrder={openOrder}
        onDate={setDate}
        refreshKey={refreshKey}
      />
    </div>
  );
}
