import { useMemo } from "react";
import { useQueries, useQuery } from "@tanstack/react-query";
import { AgGridReact } from "ag-grid-react";
import type { ColDef, ValueFormatterParams } from "ag-grid-community";
import { apiGet } from "../../api/client";
import { PanelState } from "../../components/PanelState";
import { t } from "../../i18n";
import { gridLocaleText } from "../../i18n/labels";
import type { Lang } from "../../state/prefs";
import { formatVndFull } from "../../format/vnd";
import { formatQty } from "../../format/qty";
import { formatMarketTs } from "../../format/time";
import { buildGridTheme, gridDefaultColDef } from "../../theme/agGridTheme";
import { portfolioQuery } from "./portfolioQuery";

type Row = {
  code: string;
  status: "pending" | "error" | "ok";
  cash_vnd?: string;
  positions?: string;
  last_fill_ts?: string;
};

/** Every portfolio the API lists, as of the context date and slot. Read-only. */
export function PortfolioList({
  lang,
  date,
  slot,
  refreshKey,
}: {
  lang: Lang;
  date: string;
  slot: string;
  refreshKey: number;
}) {
  const theme = useMemo(() => buildGridTheme("quartz"), []);
  const list = useQuery({
    queryKey: ["portfolios"],
    queryFn: () => apiGet<{ code: string }[]>("/portfolios"),
    staleTime: Infinity,
  });
  const items = list.data?.body.data || [];
  const details = useQueries({
    queries: items.map((p) => portfolioQuery(p.code, date, slot, refreshKey)),
  });

  const rows: Row[] = items.map((p, i) => {
    const q = details[i];
    const d = q?.data?.body.data;
    const held = d?.holdings || [];
    return {
      code: p.code,
      status: d ? "ok" : q?.isError ? "error" : "pending",
      cash_vnd: d?.cash_vnd,
      positions: d
        ? held.map((h) => `${h.symbol} ${formatQty(h.qty, lang)}`).join(" · ") ||
          t(lang, "portfolio.list.noPositions")
        : undefined,
      last_fill_ts: d
        ? d.last_fill_ts
          ? formatMarketTs(d.last_fill_ts)
          : t(lang, "portfolio.list.noFill")
        : undefined,
    };
  });

  const cols = useMemo<ColDef<Row>[]>(() => {
    // A row still loading or failed says so; "—" is only for a loaded, empty value.
    const cell = (p: ValueFormatterParams<Row>, text: string) => {
      if (p.data?.status === "pending") return t(lang, "state.loading");
      if (p.data?.status === "error") return t(lang, "state.error");
      return text;
    };
    const plain = (p: ValueFormatterParams<Row>) => cell(p, String(p.value ?? "—"));
    return [
      { field: "code", headerName: t(lang, "portfolio.list.code"), flex: 1, minWidth: 120 },
      {
        field: "cash_vnd",
        headerName: t(lang, "portfolio.cash"),
        width: 128,
        minWidth: 120,
        type: "rightAligned",
        cellClass: "uc-num",
        valueFormatter: (p) => cell(p, formatVndFull(p.value as string | undefined, lang)),
      },
      {
        field: "positions",
        headerName: t(lang, "portfolio.list.positions"),
        flex: 3,
        minWidth: 200,
        wrapText: true,
        autoHeight: true,
        valueFormatter: plain,
      },
      {
        field: "last_fill_ts",
        headerName: t(lang, "portfolio.list.lastFill"),
        headerTooltip: t(lang, "portfolio.list.lastFill.full"),
        width: 188,
        minWidth: 180,
        valueFormatter: plain,
      },
    ];
  }, [lang]);

  return (
    <div className="uc-portfolio-list" data-testid="portfolio-list">
      <strong style={{ display: "block", padding: "0 10px 4px", fontFamily: "var(--font-ui)" }}>
        {t(lang, "portfolio.list.title")}
      </strong>
      {list.isError ? <PanelState lang={lang} kind="error" /> : null}
      <div className="ag-theme-uc">
        <AgGridReact<Row>
          theme={theme}
          rowData={rows}
          loading={list.isLoading}
          columnDefs={cols}
          defaultColDef={gridDefaultColDef}
          key={lang} // AG Grid reads localeText only at creation
          localeText={gridLocaleText(lang)}
          getRowId={(p) => p.data.code}
          domLayout="autoHeight"
        />
      </div>
    </div>
  );
}
