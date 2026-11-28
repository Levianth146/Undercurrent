import { useEffect, useId, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiGet } from "../api/client";
import { t } from "../i18n";
import type { Lang } from "../state/prefs";

export type SymbolRow = {
  symbol: string;
  exchange?: string | null;
  name?: string | null;
  lot_size?: number | null;
};

export function useSymbols() {
  return useQuery({
    queryKey: ["symbols"],
    queryFn: () => apiGet<SymbolRow[]>("/symbols"),
    staleTime: Infinity,
  });
}

/** Prefix matches first, then substring matches on symbol or name. */
export function filterSymbols(rows: SymbolRow[], query: string): SymbolRow[] {
  const q = query.trim().toUpperCase();
  if (!q) return rows;
  const starts: SymbolRow[] = [];
  const rest: SymbolRow[] = [];
  for (const r of rows) {
    if (r.symbol.startsWith(q)) starts.push(r);
    else if (r.symbol.includes(q) || (r.name || "").toUpperCase().includes(q)) rest.push(r);
  }
  return [...starts, ...rest];
}

function optionMeta(r: SymbolRow): string {
  return [r.name, r.exchange].filter(Boolean).join(" · ");
}

/**
 * Searchable symbol picker over /v1/symbols. Only symbols in the universe are
 * committed through onChange; anything else stays a draft marked invalid.
 */
export function SymbolCombobox({
  lang,
  value,
  onChange,
  onValidity,
  id,
  testId,
  width = 96,
}: {
  lang: Lang;
  value: string;
  onChange: (symbol: string) => void;
  onValidity?: (valid: boolean) => void;
  id?: string;
  testId?: string;
  width?: number;
}) {
  const autoId = useId();
  const inputId = id || `sym-${autoId}`;
  const listId = `${inputId}-list`;
  const q = useSymbols();
  const rows = useMemo(() => q.data?.body.data || [], [q.data]);
  const known = useMemo(() => new Set(rows.map((r) => r.symbol)), [rows]);
  const [draft, setDraft] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const [pos, setPos] = useState({ top: 0, left: 0, minWidth: 0 });
  const inputRef = useRef<HTMLInputElement>(null);
  const text = draft ?? value;
  const openList = () => {
    const r = inputRef.current?.getBoundingClientRect();
    if (r) setPos({ top: r.bottom + 1, left: r.left, minWidth: r.width });
    if (draft == null) setActive(Math.max(rows.findIndex((row) => row.symbol === value), 0));
    setOpen(true);
  };
  const matches = useMemo(() => filterSymbols(rows, draft ?? ""), [rows, draft]);
  const activeSym = open ? matches[active]?.symbol : undefined;
  useEffect(() => {
    if (!activeSym) return;
    document.getElementById(`${listId}-${activeSym}`)?.scrollIntoView?.({ block: "nearest" });
  }, [activeSym, listId]);
  const invalid = draft != null && rows.length > 0 && !known.has(draft.trim().toUpperCase());

  const commit = (sym: string) => {
    setDraft(null);
    setOpen(false);
    onValidity?.(true);
    if (sym !== value) onChange(sym);
  };

  const onText = (raw: string) => {
    const next = raw.toUpperCase();
    setDraft(next);
    openList();
    setActive(0);
    const ok = !rows.length || known.has(next.trim());
    onValidity?.(ok);
    if (ok && next.trim() && known.has(next.trim())) onChange(next.trim());
  };

  return (
    <span className="uc-combobox" style={{ width }}>
      <input
        ref={inputRef}
        id={inputId}
        role="combobox"
        aria-expanded={open}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-invalid={invalid || undefined}
        aria-activedescendant={open && matches[active] ? `${listId}-${matches[active].symbol}` : undefined}
        autoComplete="off"
        spellCheck={false}
        value={text}
        data-testid={testId}
        onFocus={(e) => e.currentTarget.select()}
        onClick={(e) => {
          if (open) return;
          e.currentTarget.select();
          openList();
        }}
        onChange={(e) => onText(e.target.value)}
        onBlur={() => {
          setOpen(false);
          if (draft != null && !invalid) setDraft(null);
        }}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") {
            e.preventDefault();
            if (!open) openList();
            else setActive((i) => Math.min(i + 1, Math.max(matches.length - 1, 0)));
          } else if (e.key === "ArrowUp") {
            e.preventDefault();
            setActive((i) => Math.max(i - 1, 0));
          } else if (e.key === "Enter") {
            const exact = draft != null && known.has(draft.trim()) ? draft.trim() : null;
            const pick = open ? matches[active]?.symbol : exact;
            if (pick) {
              e.preventDefault();
              commit(pick);
            } else if (invalid) {
              e.preventDefault();
            }
          } else if (e.key === "Escape") {
            if (open || draft != null) {
              e.preventDefault();
              e.stopPropagation();
              setOpen(false);
              setDraft(null);
              onValidity?.(true);
            }
          }
        }}
      />
      <button
        type="button"
        className="uc-combobox-toggle"
        // Pointer affordance only: the keyboard opens the list with ArrowDown on the input.
        tabIndex={-1}
        aria-label={t(lang, "symbol.open")}
        title={t(lang, "symbol.open")}
        aria-expanded={open}
        aria-controls={listId}
        data-testid={testId ? `${testId}-toggle` : undefined}
        // Keeps focus in the input, so blur does not close the list before the click lands.
        onMouseDown={(e) => e.preventDefault()}
        onClick={() => {
          if (open) {
            setOpen(false);
            return;
          }
          inputRef.current?.focus();
          openList();
        }}
      >
        ▾
      </button>
      {open && matches.length ? (
        <ul
          id={listId}
          role="listbox"
          className="uc-combobox-list"
          style={pos}
          data-testid={testId ? `${testId}-list` : undefined}>
          {matches.map((r, i) => (
            <li
              key={r.symbol}
              id={`${listId}-${r.symbol}`}
              role="option"
              aria-selected={i === active}
              data-active={i === active || undefined}
              data-testid={testId ? `${testId}-option-${r.symbol}` : undefined}
              onMouseDown={(e) => {
                e.preventDefault();
                commit(r.symbol);
              }}
              onMouseEnter={() => setActive(i)}
            >
              <span className="uc-combobox-sym" translate="no">
                {r.symbol}
              </span>
              <span className="uc-combobox-meta">{optionMeta(r)}</span>
            </li>
          ))}
        </ul>
      ) : null}
      {open && draft && !matches.length ? (
        <div className="uc-combobox-list uc-combobox-empty" style={pos} role="status">
          {t(lang, q.isLoading ? "state.loading" : "symbol.none")}
        </div>
      ) : null}
    </span>
  );
}
