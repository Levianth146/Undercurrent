# Data Dictionary · Từ điển dữ liệu

**🇬🇧 At a glance.** This is the column-level dictionary for the tables in [`schema.sql`](schema.sql): for each column it gives the **unit**, the **provider field** it comes from, and notes on quirks. Read it when you need to know *what a stored number means* or *which provider field produced it*. Eight schemas: `ref` (reference, SSI daily history), `mkt` (quotes, index), `flow` (foreign), `deriv` (futures), `analytics` (bars, metrics, alerts, book events), `exec` (simulated orders), `risk` (portfolio), `ops` (operations, data quality). Conventions: prices in whole VND (`NUMERIC(18,2)`), quantities in shares (`BIGINT`), time as `timestamptz`, `session_date` in `Asia/Ho_Chi_Minh`. Keep this file in sync with `docs/schema.sql`. Only columns that need a note are listed; the architecture is in [`ARCHITECTURE.en.md`](ARCHITECTURE.en.md#7-data-model).

**🇻🇳 Tóm tắt.** Đây là từ điển mức cột cho các bảng trong [`schema.sql`](schema.sql): mỗi cột có **đơn vị**, **trường của nhà cung cấp** mà nó lấy từ đó, và ghi chú về các điểm đáng lưu ý. Đọc khi bạn cần biết *một con số đã lưu có nghĩa gì* hoặc *do trường nào của nhà cung cấp tạo ra*. Tám schema: `ref` (tham chiếu, lịch sử ngày SSI), `mkt` (báo giá, chỉ số), `flow` (khối ngoại), `deriv` (phái sinh), `analytics` (bar, chỉ số, cảnh báo, sự kiện sổ lệnh), `exec` (lệnh mô phỏng), `risk` (danh mục), `ops` (vận hành, chất lượng dữ liệu). Quy ước: giá là VND nguyên (`NUMERIC(18,2)`), khối lượng là cổ phiếu (`BIGINT`), thời gian là `timestamptz`, `session_date` theo `Asia/Ho_Chi_Minh`. Giữ file này đồng bộ với `docs/schema.sql`. Chỉ liệt kê các cột cần ghi chú; kiến trúc xem [`ARCHITECTURE.md`](ARCHITECTURE.md#7-mô-hình-dữ-liệu).

**Reading the table / Cách đọc bảng:** `unit` = unit of the stored value / đơn vị giá trị lưu; `source field` = provider field name / tên trường nhà cung cấp; `provider` = NEO or SSI / NEO hoặc SSI; `notes` stay in English (technical identifiers) / ghi chú giữ tiếng Anh (định danh kỹ thuật).

| table | column | unit | source field | provider | notes |
|-------|--------|------|--------------|----------|-------|
| ref.instrument | symbol | — | symbol | NEO/SSI | Canonical code |
| ref.daily_bar | open_px..close_px | VND | open_price… | SSI | Equities OHLC; indexes NULL except close≈index_value |
| ref.daily_bar | foreign_buy_val | VND | total_foreign_buy | SSI | Indexes: NULL (never 0) |
| ref.daily_bar | foreign_sell_val | VND | total_foreign_sell | SSI | Indexes: NULL |
| ref.daily_bar | foreign_net_val | VND | buy−sell / net_purchases_foreign_value | SSI | |
| ref.daily_bar | meta | JSON | extras | SSI | e.g. prop-trading |
| ref.daily_bar | fetched_at | timestamptz | bronze recv_ts | SSI | When SSI was fetched. A row is only overwritten by a fetch at least as new; identical newer data advances it. NULL = unknown |
| mkt.quote_snapshot | ts_source | enum | — | NEO | RECV for stockInfo |
| mkt.quote_snapshot | exchange_ts | timestamptz | recv_ts | NEO | No wire exchange time |
| mkt.quote_snapshot | cum_vol | shares | totalTradingVolume | NEO | Cumulative |
| mkt.quote_snapshot | session_date | date | derived from exchange_ts (Asia/Ho_Chi_Minh) | NEO | Covering index `ix_quote_day_cover` (session_date, symbol, exchange_ts) INCLUDE (recv_ts, ts_source) for per-day reads such as `/v1/dq/{date}` |
| flow.foreign_snapshot | cum_buy_vol | shares | foreignBuyVolume | NEO | Monotonic truth |
| flow.foreign_snapshot | cum_buy_val | VND | foreignBuyValue | NEO | May oscillate |
| mkt.index_snapshot | ts_source | enum | — | NEO | EXCHANGE when indexTime present |
| deriv.future_snapshot | open_interest | contracts | openInterest | NEO REST bronze | As-of join |
| deriv.future_snapshot | session_date | date | derived from exchange_ts (Asia/Ho_Chi_Minh) | NEO | Covering index `ix_future_day_cover` (session_date, symbol, exchange_ts) INCLUDE (last_px) for per-day reads such as `/v1/market/{date}` |
| ops.dq_issue | issue_type | — | — | — | MALFORMED, STALE_REGRESS, DUPLICATE_SUPPRESSED, … |
| ops.dq_issue | issue_type = CORPORATE_ACTION_REBASE | — | — | SSI | WARN, source `ssi_daily`; details: status (`applied` \| `held` \| `observed`), factor (new/old close), first_date, last_date, n_rows |
| ops.dq_issue | source | — | — | — | `pipeline` / `aggregate`; unique with (session_date, issue_type, coalesce(symbol,''), source) — ON CONFLICT DO UPDATE |
| analytics.bar | config_hash | — | — | — | F003 replace partition; in PK with symbol/bar_sec/bar_end |
| analytics.bar | open_interest | contracts | openInterest | NEO | Futures as-of; NULL for equities |
| analytics.metric | config_hash | — | — | — | F004 replace partition; in PK with symbol/name/ts |
| analytics.metric | name | — | — | — | e.g. A.dnfv, A.z, A.cusum_pos, … |
| analytics.alert | config_hash | — | — | — | F004 replace partition; in UNIQUE with run_id/symbol/type/ts |
| analytics.alert | ended_at | timestamptz | — | — | F004 class clear or FLOW_SPIKE point |
| analytics.alert | parent_alert_id | — | — | — | F004 escalation link |
| analytics.alert | side | BID\|ASK\|NULL | — | — | F005 Module B LIQUIDITY_TRAP; NULL for Module A; UNIQUE NULLS NOT DISTINCT (run_id, symbol, alert_type, side, ts, config_hash) |
| analytics.book_event | event_id | — | — | — | F005 PK serial; book_inspect --event-id |
| analytics.book_event | kind | — | — | — | PULL / SWEEP (FORMULAS §B8–§B9) |
| analytics.book_event | side | BID\|ASK | — | — | Book side casing upper |
| analytics.book_event | session_date | date | — | — | F005 replace partition (HCM session) |
| analytics.book_event | config_hash | — | — | — | F005 replace with run_id |
| analytics.book_event | run_id | — | — | — | Engine run id |
| analytics.book_event | details | JSON | — | — | dt, qty_vnd, distances, tau_*, bronze_refs |
| exec.sim_fill | config_hash | — | — | — | F007 REPLAY replace partition with order_id (like bars) |
| exec.sim_order | tca.meta | JSON | — | — | Result key {sim_logic, config_hash, pretrade_result_hash, bronze_neo_fp}; outside hashed TCA payload; finished results immutable unless sim_logic bumped (SIM_RESULT_DRIFT) |

