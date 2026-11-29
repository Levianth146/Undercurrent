import { useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiGet } from "../api/client";
import { t } from "../i18n";
import type { Lang } from "../state/prefs";
import { filterSymbols, useSymbols } from "../components/SymbolCombobox";
import { type ModuleId } from "./moduleRegistry";
import { useAppMode, visibleModules } from "../state/appMode";
import { DEFAULT_WORKSPACE, type WorkspaceId } from "./workspaces";

type Item =
  | { kind: "module"; id: ModuleId; label: string }
  | { kind: "symbol"; id: string; label: string }
  | { kind: "order"; id: string; label: string }
  | { kind: "date"; id: string; label: string };

export function CommandPalette({
  lang,
  open,
  onClose,
  onModule,
  onSymbol,
  onOrder,
  onDate,
  refreshKey,
}: {
  lang: Lang;
  open: boolean;
  onClose: () => void;
  onModule: (id: ModuleId, workspace?: WorkspaceId) => void;
  onSymbol: (sym: string) => void;
  onOrder: (id: string) => void;
  onDate: (d: string) => void;
  refreshKey: number;
}) {
  const [q, setQ] = useState("");
  const [active, setActive] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const symbols = useSymbols();
  const sessions = useQuery({
    queryKey: ["cmdk-sessions", refreshKey],
    queryFn: () => apiGet<{ session_date?: string }[] | { items?: { session_date?: string }[] }>("/sessions?limit=30"),
    enabled: open,
  });
  const orders = useQuery({
    queryKey: ["cmdk-orders", refreshKey],
    queryFn: () => apiGet<{ order_id?: number | string; symbol?: string }[] | { items?: { order_id?: number | string; symbol?: string }[] }>("/sim/orders?limit=100"),
    enabled: open,
  });
  const { publicReadonly } = useAppMode();
  useEffect(() => {
    if (open) {
      setQ("");
      requestAnimationFrame(() => inputRef.current?.focus());
    }
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  const items: Item[] = useMemo(() => {
    const needle = q.trim().toLowerCase();
    const out: Item[] = [];

    for (const m of visibleModules(publicReadonly)) {
      const label = t(lang, m.navKey);
      if (!needle || label.toLowerCase().includes(needle) || m.id.includes(needle)) {
        out.push({ kind: "module", id: m.id, label: `${t(lang, "cmdk.module")}: ${label}` });
      }
    }

    for (const s of filterSymbols(symbols.data?.body.data || [], needle)) {
      const meta = [s.name, s.exchange].filter(Boolean).join(" · ");
      out.push({
        kind: "symbol",
        id: s.symbol,
        label: `${t(lang, "cmdk.symbol")}: ${s.symbol}${meta ? ` · ${meta}` : ""}`,
      });
    }

    const rawOrd = orders.data?.body.data;
    const ordRows = Array.isArray(rawOrd)
      ? rawOrd
      : ((rawOrd as { items?: { order_id?: number | string; symbol?: string }[] })?.items || []);
    for (const o of ordRows) {
      const id = String(o.order_id ?? "");
      if (!id) continue;
      if (!needle || id.includes(needle) || String(o.symbol || "").toLowerCase().includes(needle)) {
        out.push({
          kind: "order",
          id,
          label: `${t(lang, "cmdk.order")}: #${id}${o.symbol ? ` · ${o.symbol}` : ""}`,
        });
      }
    }

    const rawSess = sessions.data?.body.data;
    const sessRows = Array.isArray(rawSess)
      ? rawSess
      : ((rawSess as { items?: { session_date?: string }[] })?.items || []);
    for (const s of sessRows) {
      const d = s.session_date;
      if (!d) continue;
      if (!needle || d.includes(needle)) {
        out.push({ kind: "date", id: d, label: `${t(lang, "cmdk.date")}: ${d}` });
      }
    }

    // Direct order id / date typed
    if (/^\d{1,8}$/.test(needle)) {
      out.unshift({ kind: "order", id: needle, label: `${t(lang, "cmdk.order")}: #${needle}` });
    }
    if (/^\d{4}-\d{2}-\d{2}$/.test(needle)) {
      out.unshift({ kind: "date", id: needle, label: `${t(lang, "cmdk.date")}: ${needle}` });
    }

    return out.slice(0, 40);
  }, [q, lang, orders.data, sessions.data, symbols.data, publicReadonly]);
  const current = Math.min(active, Math.max(items.length - 1, 0));

  if (!open) return null;

  const run = (it: Item) => {
    if (it.kind === "module") onModule(it.id, DEFAULT_WORKSPACE[it.id]);
    else if (it.kind === "symbol") onSymbol(it.id);
    else if (it.kind === "order") onOrder(it.id);
    else onDate(it.id);
    onClose();
  };

  return (
    <div className="uc-cmdk-backdrop" data-testid="cmdk" role="dialog" aria-modal="true">
      <div className="uc-cmdk">
        <input
          ref={inputRef}
          value={q}
          onChange={(e) => {
            setQ(e.target.value);
            setActive(0);
          }}
          placeholder={t(lang, "cmdk.placeholder")}
          aria-label={t(lang, "cmdk.placeholder")}
          role="combobox"
          aria-expanded={items.length > 0}
          aria-controls="uc-cmdk-list"
          aria-activedescendant={items[current] ? `cmdk-opt-${current}` : undefined}
          data-testid="cmdk-input"
          onKeyDown={(e) => {
            if (e.key === "ArrowDown") {
              e.preventDefault();
              setActive(Math.min(current + 1, items.length - 1));
            } else if (e.key === "ArrowUp") {
              e.preventDefault();
              setActive(Math.max(current - 1, 0));
            } else if (e.key === "Enter" && items[current]) {
              e.preventDefault();
              run(items[current]);
            }
          }}
        />
        <ul className="uc-cmdk-list" role="listbox" id="uc-cmdk-list">
          {items.map((it, i) => (
            <li
              key={`${it.kind}-${it.id}`}
              id={`cmdk-opt-${i}`}
              role="option"
              aria-selected={i === current}
              data-active={i === current || undefined}
            >
              <button
                type="button"
                tabIndex={-1}
                onClick={() => run(it)}
                onMouseEnter={() => setActive(i)}
                data-testid={`cmdk-${it.kind}-${it.id}`}
              >
                {it.label}
              </button>
            </li>
          ))}
          {!items.length ? (
            <li className="uc-cmdk-empty">
              {symbols.isLoading || sessions.isLoading || orders.isLoading
                ? t(lang, "state.loading")
                : t(lang, "cmdk.empty")}
            </li>
          ) : null}
        </ul>
        <div className="uc-cmdk-hint">{t(lang, "cmdk.hint")}</div>
      </div>
    </div>
  );
}
