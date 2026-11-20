# Undercurrent — Design brief

Reference: institutional front-to-risk platforms (Murex MX.3, Bloomberg/Eikon-class desks).
The user is an analyst/trader at a desk with large screens. Density, scanability and
trust beat friendliness. The screen should look like it was designed by people who build
risk systems, not by a template.

## Workspace layout
- Menu bar (top, 24 px): Undercurrent · Phiên · Thị trường · Giao dịch · Rủi ro · Báo cáo.
- Module tree (left, collapsible, 200 px): Tổng quan; Dòng ngoại; Toàn vẹn sổ lệnh;
  Trước giao dịch; Lệnh mô phỏng & TCA; Danh mục; Đánh giá batch; Phương pháp & giới hạn.
- Docked workspace (centre): tabbed panels that can be split/rearranged; layout saved
  locally. Each panel has a 22 px title strip: name · date/slot · quality tag · run_id.
- Status bar (bottom, 22 px, always visible): mode REPLAY/LIVE · NEO · SSI · data_as_of
  (GMT+7) · DQ status · engine config hash (8 chars) · API latency · clock GMT+7.

## Type
- UI: IBM Plex Sans 12 px (labels 11 px), self-hosted. Numbers, codes, times:
  IBM Plex Mono 12 px with tabular figures. Headings at most 13 px semibold.
- Numbers right-aligned; symbols left; units in the column header, not repeated per cell.

## Colour (tokens)
Light "Classic" theme (default, grey, MX.3-like) and dark "Desk" theme; user toggle in the menu bar, choice saved locally.
- Desk: bg #111417, panel #171B1F, grid line #262B31, text #D6DADF, muted #8A939C,
  accent #4C8DCB (one accent only: selection, focus, active tab).
- Classic: bg #E9ECEF, panel #F7F8F9, grid line #C9CED4, text #1E2328, muted #5D6670,
  accent #1F5F99.
- Direction only: up #3FA66B / down #D0524B (muted, never as fills of large areas).
- Severity as text tags with a 1 px left bar: INFO muted, WARN #C9A227, REJECT/ALERT
  #D0524B, STALE #8C7BB8, DEGRADED #C9A227 outline.

## Components
- Grids (AG Grid): row 22 px, header 24 px, 1 px grid lines, zebra off, hover = panel+4%,
  sortable/resizable columns, pinned symbol column, number formats from formatters.
- Forms: label left / field right, 22 px inputs, square, 1 px border; the primary action is
  one solid accent button; destructive or simulated actions need a confirm dialog that
  states "Lệnh mô phỏng — không gửi ra thị trường".
- Charts (ECharts): no chart junk, no gradients/area fills except volume bars, thin 1 px
  lines, crosshair + tooltip in mono, alert markers as small triangles; axes in muted.
- Empty/loading/error: plain text in the panel ("Đang tải…", "Không có dữ liệu cho phiên
  này", error code + message). No illustrations.
- Explanations inline: every alert/pretrade check shows value, threshold, source, time.

## Copy
Terse, domain vocabulary, Vietnamese with standard codes (ATO, ATC, VWAP, bps, IS).
No marketing words, no exclamation marks.

## Motion
Only state feedback (tab switch, row flash on update ≤ 120 ms). Nothing decorative.

## Language
Vietnamese (default) and English, switchable from the menu bar; choice saved locally.
All UI strings come from message catalogs (vi.json, en.json) with identical keys — no
hard-coded text in components. Domain codes stay untranslated in both (ATO, ATC, VWAP,
bps, IS, T+2, PULL/WALL/SWEEP, alert class names). Number/date formats follow the
selected language (vi-VN: 1.234.567; en-US: 1,234,567); times always GMT+7. The disclaimer
has an approved text per language.
