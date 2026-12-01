import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ModuleRegistry, AllCommunityModule } from "ag-grid-community";
import { RiskOverviewPanel } from "./RiskOverviewPanel";

ModuleRegistry.registerModules([AllCommunityModule]);

const OVERVIEW = {
  limits: { weight: { warn: 0.2, reject: 0.3 } },
  weights: [],
  pretrade_rejects: [] as unknown[],
  alerts: [],
  cash: { cash_vnd: "0", nav_vnd: "0", buy_reserve_vnd: "0", available_vnd: "0" },
  settlement: [],
};

/** The panel against an API in the given mode; `mode: null` = the mode cannot be read. */
function show(lang: "vi" | "en", mode: boolean | null, rejects: unknown[] = []) {
  vi.stubGlobal("fetch", async (url: string) => {
    if (String(url).endsWith("/mode")) {
      if (mode === null) return new Response("{}", { status: 404 });
      return Response.json({ data: { public_readonly: mode } });
    }
    return Response.json({ quality: "OK", data: { ...OVERVIEW, pretrade_rejects: rejects } });
  });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <RiskOverviewPanel
        lang={lang}
        date="2026-11-19"
        slot="10:30"
        refreshKey={0}
        onOpenSymbol={() => {}}
      />
    </QueryClientProvider>,
  );
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("rejected pre-trade checks in the public version", () => {
  it.each([
    ["vi", "Bản công khai chỉ đọc nên không lưu lệnh của người xem; mục này chỉ có ở bản chạy nội bộ."],
    [
      "en",
      "The public version is read-only and does not store viewers' orders; this section is only available on the internal deployment.",
    ],
  ] as const)("says so instead of an empty table, without a zero count (%s)", async (lang, text) => {
    show(lang, true);
    const note = await screen.findByTestId("risk-rejects-public-note");
    expect(note.textContent).toBe(text);
    expect(screen.queryByTestId("risk-rejects-grid")).toBeNull();
    expect(screen.getByTestId("risk-rejects").querySelector("header .uc-muted")).toBeNull();
    // Lists that the public database does hold stay tables, even when empty.
    expect(screen.getByTestId("risk-alerts-grid")).toBeTruthy();
  });

  it.each([false, null])("keeps the table when not known to be public (%s)", async (mode) => {
    show("vi", mode);
    expect(await screen.findByTestId("risk-rejects-grid")).toBeTruthy();
    await new Promise((r) => setTimeout(r, 50));
    expect(screen.queryByTestId("risk-rejects-public-note")).toBeNull();
  });

  it("shows rows if the API returns any", async () => {
    show("vi", true, [
      { as_of: "2026-11-19T10:00:00+07:00", symbol: "VIC", side: "BUY", reject_checks: [] },
    ]);
    expect(await screen.findByTestId("risk-rejects-grid")).toBeTruthy();
    await new Promise((r) => setTimeout(r, 50));
    expect(screen.queryByTestId("risk-rejects-public-note")).toBeNull();
  });
});
