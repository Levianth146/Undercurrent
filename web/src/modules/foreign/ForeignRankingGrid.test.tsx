import { afterEach, describe, expect, it } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import { ModuleRegistry, AllCommunityModule } from "ag-grid-community";
import fixture from "../../../../reports/foreign/2026-11-16.json";
import { ForeignRankingGrid, type ForeignRankRow } from "./ForeignRankingGrid";

ModuleRegistry.registerModules([AllCommunityModule]);

const ranking1030 = (fixture as { rankings: Record<string, ForeignRankRow[]> }).rankings["10:30"];

afterEach(() => {
  cleanup();
});

describe("ForeignRankingGrid field mapping", () => {
  it("maps API s_pos/s_neg/abs_z (not S_plus/zA)", () => {
    const top = ranking1030[0]!;
    expect(top.symbol).toBe("BSR");
    expect(top.s_pos).toBe(41.13);
    expect(top.s_neg).toBe(0.0);
    expect(top.abs_z).toBe(0.92);
    expect((top as { S_plus?: number }).S_plus).toBeUndefined();
    expect((top as { zA?: number }).zA).toBeUndefined();

    const bid = ranking1030[1]!;
    expect(bid.symbol).toBe("BID");
    expect(bid.s_neg).toBe(24.0);
    expect(bid.abs_z).toBe(1.23);
  });

  it("renders 10:30 fixture ranking values", async () => {
    const { unmount } = render(
      <ForeignRankingGrid lang="vi" rows={ranking1030.slice(0, 5)} />,
    );
    const grid = await screen.findByTestId("foreign-ranking-grid");
    // Wait for AG Grid cells
    await screen.findByText("BSR");
    expect(within(grid).getByText("BSR")).toBeTruthy();
    expect(within(grid).getAllByText("Tích lũy âm thầm").length).toBeGreaterThanOrEqual(1);
    expect(within(grid).getByText("41.13")).toBeTruthy();
    expect(within(grid).getByText("0.92")).toBeTruthy();
    expect(within(grid).getByText("BID")).toBeTruthy();
    expect(within(grid).getAllByText("Phân phối âm thầm").length).toBeGreaterThanOrEqual(1);
    expect(within(grid).getByText("24.00")).toBeTruthy();
    expect(within(grid).getAllByText("1.23").length).toBeGreaterThanOrEqual(1);
    unmount();
  });
});
