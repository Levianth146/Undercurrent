import type { GridApi, Column } from "ag-grid-community";

/** Expand columns to fill the grid viewport; keep minWidths; flex text cols. */
export function fitAgGridToViewport(api: GridApi | null | undefined): void {
  if (!api) return;
  try {
    api.sizeColumnsToFit({
      defaultMinWidth: 64,
      columnLimits: api.getColumns()?.map((c: Column) => ({
        key: c.getColId(),
        minWidth: c.getMinWidth() ?? 64,
      })),
    });
  } catch {
    api.sizeColumnsToFit();
  }
}
