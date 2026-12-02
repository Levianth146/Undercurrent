# Undercurrent — Design brief

**🇬🇧 At a glance.** The design brief for the web interface: a dense, trustworthy, desk-style console (reference: institutional front-to-risk platforms), not a marketing page. It fixes the workspace layout (menu bar, module tree, dockable panels, status bar), the single source of design tokens (`web/src/theme/tokens.css`), type (IBM Plex), the two themes (dark default, light), the Vietnamese price-board colour convention (green up, red down, yellow reference, purple ceiling, blue floor) with shapes so colour never stands alone, component rules (grids, forms, charts), terse domain copy, minimal motion, and bilingual Vietnamese/English via catalogues with identical keys. Missing data is never shown as 0. For how to *use* the screens see [`USER_GUIDE.en.md`](USER_GUIDE.en.md).

**🇻🇳 Tóm tắt.** Bản yêu cầu thiết kế cho giao diện web: một bàn làm việc dày thông tin, đáng tin, kiểu phòng giao dịch (tham chiếu: các nền tảng front-to-risk của tổ chức), không phải trang quảng cáo. Tài liệu chốt bố cục (thanh menu, cây module, các panel ghép được, thanh trạng thái), nguồn token thiết kế duy nhất (`web/src/theme/tokens.css`), kiểu chữ (IBM Plex), hai giao diện (tối mặc định, sáng), quy ước màu bảng điện Việt Nam (xanh tăng, đỏ giảm, vàng tham chiếu, tím trần, xanh dương sàn) kèm hình dạng để màu không đứng một mình, quy tắc thành phần (bảng, biểu mẫu, biểu đồ), câu chữ ngắn gọn theo thuật ngữ chuyên ngành, chuyển động tối thiểu, và song ngữ Việt/Anh qua catalog có cùng khoá. Dữ liệu thiếu không bao giờ hiện là 0. Cách *dùng* các màn hình: [`USER_GUIDE.md`](USER_GUIDE.md).

> The detailed brief below is in English. / Phần chi tiết bên dưới bằng tiếng Anh.


Reference: institutional front-to-risk platforms (Murex MX.3, Bloomberg/Eikon-class desks).
The user is an analyst/trader at a desk with large screens. Density, scanability and
trust beat friendliness. The screen should look like it was designed by people who build
risk systems, not by a template.

## Workspace layout
- Menu bar (top, 32 px): Undercurrent · Phiên · Thị trường · Giao dịch · Rủi ro · Báo cáo.
- Module tree (left, collapsible, 200 px): Tổng quan; Dòng ngoại; Toàn vẹn sổ lệnh;
  Trước giao dịch; Lệnh mô phỏng & TCA; Danh mục; Đánh giá batch; Phương pháp & giới hạn.
- Docked workspace (centre): tabbed panels that can be split/rearranged; layout saved
  locally. Each panel has a 28 px title strip: name · date/slot · quality tag · run_id.
- Status bar (bottom, 24 px, always visible): mode REPLAY/LIVE · NEO · SSI · data_as_of
  (GMT+7) · DQ status · engine config hash (8 chars) · API latency · clock GMT+7.

## Tokens
`web/src/theme/tokens.css` is the single source. Components use the CSS variables and do not
repeat values: type scale `--fs-xs…--fs-3xl` (11/12/13/16/20/24/36), spacing `--sp-*` on a
4/8 grid, radius `--radius` 4 px and `--radius-lg` 6 px (never more), 1 px hairlines
(`--grid`, `--grid-strong` for controls). Console and landing share the tokens.

## Type
- UI text and aligned numbers: IBM Plex Sans 12 px (labels 11 px), self-hosted, with full
  Vietnamese coverage and tabular figures (`--font-ui`, `--font-num`).
- Hashes, codes and snippets: IBM Plex Mono (`--font-code`). The bundled Mono file has no
  Vietnamese glyphs, so it is not used for values that can carry Vietnamese units.
- Panel headings at most 13 px semibold. Numbers right-aligned; symbols left; units in the
  column header, not repeated per cell.

## Colour
Two themes: **Tối** (default) and **Sáng**; toggle in the menu bar and on the landing page,
choice saved locally. Surfaces are neutral graphite / grey; one accent (selection, focus,
active tab, primary action).

- VN board convention, both themes: tăng green (`--mk-up`), giảm red (`--mk-down`), tham chiếu
  yellow (`--mk-ref`), trần purple (`--mk-ceil`), sàn blue (`--mk-floor`). Colour never stands
  alone: signed values plus ▲ / ▼ / bar shapes. Trần and sàn are applied only where the API
  states them; the UI does not derive price bands.
- One level scale with a shape for each: Thông tin (ring, muted), Chú ý (dot, yellow),
  Cảnh báo (triangle, orange), Từ chối (square, red). Used by severity tags and grid cells.
  An alert `WARN` reads "Chú ý"; a gate-check `WARN` reads "Cảnh báo". STALE violet.

## Components
- Grids (AG Grid): row and header 28 px, 1 px grid lines, sticky header, zebra off, hover is
  one surface step, sortable/resizable columns, pinned symbol column, formats from formatters.
- Panels: 28 px title strip, title left, actions right. Workspace tabs mark the active one
  with a raised surface and a 2 px accent bar. A dock tab strip appears only with two or more
  open panels.
- Forms: label left / field right, 24 px controls, 1 px border; the primary action is one
  solid accent button; destructive or simulated actions need a confirm dialog that states
  "Lệnh mô phỏng — không gửi ra thị trường".
- Every interactive element has a visible `:focus-visible` outline.
- Charts (ECharts): no chart junk, no gradients/area fills except volume bars, thin lines,
  crosshair + tooltip, alert markers as small triangles; axes in muted. Chart colours come
  from `useChartColors()` so a theme switch repaints them.
- Empty/loading/error: plain text in the panel ("Đang tải…", "Không có dữ liệu cho phiên
  này", error code + message). Missing data is never shown as 0. No illustrations.
- Landing: same identity; the right half of the hero is a mini view of one stored session
  (per-minute foreign flow and CUSUM S⁺ from the API).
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
