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
import { t } from "../i18n";
import { OverviewPanel } from "../modules/overview/OverviewPanel";
import { ForeignPanel } from "../modules/foreign/ForeignPanel";
import { BookPanel } from "../modules/book/BookPanel";
import { PretradePanel } from "../modules/pretrade/PretradePanel";
import { BlotterPanel } from "../modules/blotter/BlotterPanel";
import { PortfolioPanel } from "../modules/portfolio/PortfolioPanel";
import { BatchEvalPanel } from "../modules/batchEval/BatchEvalPanel";
import { MethodPanel } from "../modules/method/MethodPanel";

export function App() {
  const qc = useQueryClient();
  const initial = useMemo(() => loadPrefs(), []);
  const [lang, setLang] = useState<Lang>(initial.lang);
  const [theme, setTheme] = useState<ThemeId>(initial.theme);
  const [ctx, setCtx] = useState(() => loadSharedContext());
  const [active, setActive] = useState<ModuleId>("overview");
  const [refreshKey, setRefreshKey] = useState(0);
  const [batchRunId] = useState("");
  const [pins, setPins] = useState(() => loadPins());
  const eff = effectiveContext(ctx, pins[active]);

  const onLang = useCallback((l: Lang) => {
    setLang(l);
    savePrefs({ lang: l, theme });
  }, [theme]);

  const onTheme = useCallback((th: ThemeId) => {
    setTheme(th);
    savePrefs({ lang, theme: th });
  }, [lang]);

  const onRefresh = useCallback(() => {
    setRefreshKey((k) => k + 1);
    void qc.invalidateQueries();
  }, [qc]);

  const setSlot = (slot: string) => {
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

  let body;
  switch (active) {
    case "overview":
      body = <OverviewPanel lang={lang} date={eff.date} slot={eff.slot} refreshKey={refreshKey} />;
      break;
    case "foreign":
      body = (
        <ForeignPanel
          lang={lang}
          date={eff.date}
          slot={eff.slot}
          onSlot={setSlot}
          refreshKey={refreshKey}
        />
      );
      break;
    case "book":
      body = <BookPanel lang={lang} date={eff.date} slot={eff.slot} refreshKey={refreshKey} />;
      break;
    case "pretrade":
      body = <PretradePanel lang={lang} date={eff.date} slot={eff.slot} />;
      break;
    case "blotter":
      body = <BlotterPanel lang={lang} refreshKey={refreshKey} />;
      break;
    case "portfolio":
      body = <PortfolioPanel lang={lang} date={eff.date} refreshKey={refreshKey} />;
      break;
    case "batch":
      body = <BatchEvalPanel lang={lang} runId={batchRunId} refreshKey={refreshKey} />;
      break;
    case "method":
      body = <MethodPanel lang={lang} />;
      break;
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%" }}>
      <MenuBar lang={lang} theme={theme} onLang={onLang} onTheme={onTheme} onRefresh={onRefresh} />
      <div style={{ display: "flex", flex: 1, minHeight: 0 }}>
        <ModuleTree lang={lang} active={active} onOpen={setActive} />
        <div style={{ flex: 1, display: "flex", flexDirection: "column", minWidth: 0 }}>
          <div style={{ height: 22, padding: "0 8px", display: "flex", alignItems: "center", gap: 8, borderBottom: "1px solid var(--grid)", background: "var(--panel)" }}>
            <span style={{ fontFamily: "var(--font-mono)", color: "var(--muted)" }}>
              {eff.date} {eff.slot}
            </span>
            <button type="button" onClick={togglePin}>
              {pins[active]?.pinned ? t(lang, "pin.unpin") : t(lang, "pin.pin")}
            </button>
          </div>
          <DockHost lang={lang} active={active} onSelect={setActive}>
            {body}
          </DockHost>
        </div>
      </div>
      <StatusBar lang={lang} refreshKey={refreshKey} />
    </div>
  );
}
