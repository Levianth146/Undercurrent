# Public read-only API — endpoint audit

**🇬🇧 At a glance.** The endpoint-by-endpoint audit of the public build (`PUBLIC_READONLY=true`): 32 routes allowed, 2 write routes refused with 403, 2 Ops routes hidden with 404, no WebSocket. It shows how each request is decided (methods → allowlist → per-IP limits → one compute at a time → cache headers → parameter validation), which database tables each route reads, and the evidence that **no route can reach NEO/SSI credentials or place a real order** (import-closure test, read-only database role, `tests/test_no_trading.py`). Use it to review the public attack surface. Design context: [`ARCHITECTURE.en.md`](ARCHITECTURE.en.md#12-api-and-the-public-read-only-mode).

**🇻🇳 Tóm tắt.** Kiểm toán từng endpoint của bản công khai (`PUBLIC_READONLY=true`): cho phép 32 route, 2 route ghi bị từ chối bằng 403, 2 route Vận hành bị ẩn bằng 404, không có WebSocket. Tài liệu cho thấy mỗi yêu cầu được quyết định thế nào (phương thức → danh sách cho phép → giới hạn theo IP → mỗi lúc một phép tính → header cache → kiểm tra tham số), mỗi route đọc bảng CSDL nào, và bằng chứng rằng **không route nào chạm tới khoá NEO/SSI hay đặt được lệnh thật** (test bao đóng import, vai trò CSDL chỉ đọc, `tests/test_no_trading.py`). Dùng để rà soát bề mặt tấn công công khai. Bối cảnh thiết kế: [`ARCHITECTURE.md`](ARCHITECTURE.md#12-api-và-chế-độ-công-khai-chỉ-đọc).

> The detailed audit below is in English. / Phần kiểm toán chi tiết bên dưới bằng tiếng Anh.


Scope: the API with `PUBLIC_READONLY=true`. Code: `src/undercurrent/api/public_mode.py`.
Totals: 32 routes allowed, 2 write routes refused (403), 2 Ops routes hidden (404).
`/docs`, `/redoc` and `/openapi.json` are also 404. There is no WebSocket route; any
WebSocket upgrade is closed.

## How a request is decided

1. Every method except GET, HEAD and OPTIONS gets 403 on every path, before routing.
   The only exception is `POST /v1/pretrade`. Reset, cycle and lock operations have no
   HTTP route; this rule would also refuse one added later until it is listed.
   That request's body is capped at 16 KB → 413.
2. A matched route must be listed as read or compute. An unlisted route is 404.
3. Per IP: reads 600/min (burst 200), computes 30/min (burst 18) → 429.
4. One compute runs at a time; up to 4 wait at most 15 s → 503.
5. At most 7 reads run at a time, so the 8-connection pool is never exhausted; others wait
   up to 30 s → 503.
6. Cache headers: a successful GET with data whose URL names a locked day before today is
   `public` with an `ETag`; every other response is `no-store` (an unhandled 500 has no
   `Cache-Control`). Route list: `LOCKED_DAY_ROUTES`; rules: `docs/DEPLOY.md` step 11.
7. A bad query, path or body value is 422 `BAD_PARAM` with a vi/en message that names the
   parameter and never repeats the value (`src/undercurrent/api/params.py`; both modes).

## Routes

"Tables read" is the SQL captured while calling each route once against the local database
(one parameter set per route), so a branch that did not run is not listed unless noted.

| Method | Route | Public | Class | Tables read | Writes in public mode | Reaches NEO/SSI credentials or real orders |
|---|---|---|---|---|---|---|
| GET | `/v1/bars/{session_date}/{symbol}` | yes | read | analytics.alert, analytics.bar, analytics.book_event, ops.dq_issue, ops.stage_run | none | no |
| GET | `/v1/batch-eval` | yes | read | files: reports/tca | none | no |
| GET | `/v1/batch-eval/{run_id}` | yes | read | files: reports/tca | none | no |
| GET | `/v1/book/events/{event_id}` | yes | read | analytics.book_event, mkt.quote_snapshot | none | no |
| GET | `/v1/book/{session_date}` | yes | read | analytics.alert, analytics.bar, analytics.book_event, ops.dq_issue, ops.stage_run | none | no |
| GET | `/v1/book/{session_date}/terrain` | yes | read | analytics.alert, analytics.bar, analytics.book_event, mkt.quote_snapshot, ops.dq_issue, ops.stage_run | none | no |
| GET | `/v1/book/{session_date}/timeline` | yes | read | analytics.alert, analytics.bar, analytics.book_event, mkt.quote_snapshot, ops.dq_issue, ops.stage_run | none | no |
| GET | `/v1/calendar` | yes | read | ops.stage_run | none | no |
| GET | `/v1/context` | yes | read | ops.stage_run | none | no |
| GET | `/v1/dq/trend` | no | Ops only, 404 | not executed | none | no |
| GET | `/v1/dq/{session_date}` | yes | read | mkt.index_snapshot, mkt.quote_snapshot, ops.dq_issue, flow.foreign_snapshot (fallback); files: reports/dq | none | no |
| GET | `/v1/foreign/{session_date}` | yes | read | analytics.alert, analytics.bar, analytics.book_event, analytics.metric, ops.dq_issue, ops.stage_run | none | no |
| GET | `/v1/foreign/{session_date}/{symbol}` | yes | read | analytics.alert, analytics.bar, analytics.book_event, analytics.metric, ops.dq_issue, ops.stage_run | none | no |
| GET | `/v1/health` | yes | read | mkt.quote_snapshot, ops.conn_event, ops.dq_issue, ops.stage_run, ref.daily_bar, ref.trading_calendar | none | no |
| GET | `/v1/landing` | yes | read | analytics.alert, exec.sim_order, ops.dq_issue, ops.stage_run, ref.instrument; files: docs/locks (read) | none | no |
| GET | `/v1/market/{session_date}` | yes | read | analytics.bar, deriv.future_snapshot, mkt.index_snapshot, mkt.quote_snapshot, ref.daily_bar, ref.instrument | none | no |
| GET | `/v1/market/{session_date}/intraday` | yes | read | analytics.alert, analytics.bar, analytics.book_event, mkt.index_snapshot, ops.dq_issue, ops.stage_run | none | no |
| GET | `/v1/method/examples` | yes | read | analytics.alert, analytics.book_event, exec.sim_order | none | no |
| GET | `/v1/mode` | yes | read | none | none | no |
| GET | `/v1/orders/{order_id}/lifecycle` | yes | read | exec.sim_fill, exec.sim_order | none | no |
| GET | `/v1/pipeline` | no | Ops only, 404 | not executed | none | no |
| GET | `/v1/portfolio/{code}` | yes | read | exec.sim_fill, exec.sim_order, mkt.quote_snapshot, risk.portfolio, risk.portfolio_snapshot | none | no |
| GET | `/v1/portfolio/{code}/analysis` | yes | read | exec.sim_fill, exec.sim_order, mkt.quote_snapshot, ops.dq_issue, ops.stage_run, risk.portfolio, risk.portfolio_snapshot | none | no |
| GET | `/v1/portfolios` | yes | read | risk.portfolio | none | no |
| POST | `/v1/pretrade` | yes | compute | analytics.alert, analytics.book_event, analytics.metric, exec.sim_fill, exec.sim_order, mkt.quote_snapshot, ops.audit_log, ops.conn_event, ops.dq_issue, ref.daily_bar, risk.portfolio; files: configs | none | no |
| GET | `/v1/pretrade/context` | yes | read | exec.sim_fill, exec.sim_order, mkt.quote_snapshot, ops.conn_event, ops.dq_issue, ref.daily_bar, risk.portfolio, risk.portfolio_snapshot | none | no |
| GET | `/v1/pretrade/cost-curve` | yes | compute | mkt.quote_snapshot, ops.conn_event, ops.dq_issue, ref.daily_bar; files: configs | none | no |
| GET | `/v1/pretrade/cost-surface` | yes | compute | mkt.quote_snapshot, ops.conn_event, ops.dq_issue, ref.daily_bar; files: configs | none | no |
| GET | `/v1/risk/overview` | yes | read | analytics.alert, exec.sim_fill, exec.sim_order, mkt.quote_snapshot, ops.audit_log, risk.portfolio, risk.portfolio_snapshot; files: configs | none | no |
| GET | `/v1/sessions` | yes | read | ops.dq_issue, ops.stage_run | none | no |
| GET | `/v1/sim/orders` | yes | read | exec.sim_fill, exec.sim_order | none | no |
| POST | `/v1/sim/orders` | no | write, 403 | not executed | none | no |
| GET | `/v1/sim/orders/{order_id}` | yes | read | exec.sim_fill, exec.sim_order | none | no |
| POST | `/v1/sim/orders/{order_id}/cancel` | no | write, 403 | not executed | none | no |
| GET | `/v1/sim/orders/{order_id}/fills` | yes | read | exec.sim_fill, exec.sim_order | none | no |
| GET | `/v1/symbols` | yes | read | ref.instrument | none | no |

`POST /v1/pretrade` writes one `ops.audit_log` row in local mode. In public mode it
only computes.

## No route reaches NEO/SSI credentials or real orders

| Claim | Evidence |
|---|---|
| No code path from the API to a NEO or SSI client. | `test_api_import_closure_has_no_provider_clients_or_credentials` walks every import reachable from `undercurrent.api`, including imports inside functions. `providers.neo.auth/rest/stream`, `providers.ssi`, `collector` and `cycle` are unreachable. The only provider modules reached are `providers.neo.peek` and `providers.neo.topics`, which parse stored frames. |
| The one skipped branch is a CLI entry point. | `execution.cli.main()` imports the cycle runner, which leads to SSI code. The walk skips `main()` bodies, and `test_api_never_calls_a_cli_main` keeps the API from importing one. |
| The API has no outbound market or trading client. | The same walk fails if API-reachable code imports `httpx`, `requests`, `aiohttp`, `websockets`, `http` or `socket`. The Sentry SDK is the one outbound library. |
| Credentials are not in the process. | `assert_public_safe` stops startup if any NEO or SSI credential setting is non-empty. The EC2 unit runs as a separate user with its own `.env` (`docs/DEPLOY.md`). |
| Credential fields are read in two places only. | `common.sentry_setup` (to redact them from error reports) and the startup refusal above. |
| No order endpoint exists in the source tree. | `tests/test_no_trading.py`. |
| Allowed routes cannot write. | `tests/contract/api/test_public_readonly_db.py` calls every allowed route on a session with `default_transaction_read_only=on`; its control case shows the local-mode audit insert failing there. The deployment also uses a SELECT-only role (`infra/db/readonly_role.sql`). |

## What the public can see

Market data derived from NEO and SSI feeds, analytics results, and the **simulated**
orders, fills and portfolios, including `exec.sim_order.notes` and the pre-trade and TCA
JSON. Check the data providers' redistribution terms before publishing the URL.
