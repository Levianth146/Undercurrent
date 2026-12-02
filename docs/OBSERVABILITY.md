# Observability — Sentry (F010 / F010b)

**🇬🇧 At a glance.** Error tracking with Sentry for the collector (EC2), the API, the cycle runner and the web app. It is **off by default** (an empty DSN disables it), is also off in CI and under pytest, never records Session Replay, and scrubs sensitive data (credential and token fields, URL query strings, and any live secret value) before anything leaves the process. Use it to learn about crashes and 5xx errors; it is not a metrics or tracing system. Contents: how to enable/disable per process · what is sent · what is **not** sent · scrubbing rules · an owner self-test · code entry points. Never commit a real DSN.

**🇻🇳 Tóm tắt.** Theo dõi lỗi bằng Sentry cho collector (EC2), API, trình chạy chu trình và ứng dụng web. **Mặc định tắt** (DSN rỗng là tắt), cũng tắt trong CI và khi chạy pytest, không ghi Session Replay, và làm sạch dữ liệu nhạy cảm (trường khoá và token, chuỗi truy vấn trong URL, và mọi giá trị bí mật đang dùng) trước khi bất cứ gì rời tiến trình. Dùng để biết về sự cố và lỗi 5xx; không phải hệ thống đo lường hay truy vết. Nội dung: bật/tắt theo từng tiến trình · cái gì được gửi · cái gì **không** được gửi · quy tắc làm sạch · tự kiểm tra cho chủ dự án · điểm vào trong mã. Không bao giờ commit DSN thật.

> The detailed reference below is in English. / Phần chi tiết bên dưới bằng tiếng Anh.


Error tracking for **collector** (EC2), **API** (FastAPI), **cycle runner**, and **web** (React). No Session Replay. No UI redesign.

## Enable / disable

| Process | Env var | Empty value |
|---------|---------|-------------|
| API | `SENTRY_DSN_API` | disabled |
| Cycle | `SENTRY_DSN_CYCLE` | disabled |
| Collector | `SENTRY_DSN_COLLECTOR` | disabled |
| Web | `VITE_SENTRY_DSN_WEB` | disabled |

Also always disabled when:

- `CI=1` / `true` / `yes`
- pytest is running (`PYTEST_CURRENT_TEST` set)
- `SENTRY_DISABLED=1`

Never commit real DSNs. Root `.env.example` and `web/.env.example` list empty placeholders only.

`SENTRY_ENVIRONMENT` = `dev` | `ec2` (default `dev`).  
`release` = `SENTRY_RELEASE` if set (EC2 has no `.git`), else `git rev-parse --short HEAD`.  
Web release = `VITE_GIT_SHA` injected via Vite `define` (same fallbacks).

Fixed `server_name`: `collector-ec2` (collector), `api-dev` (API). Cycle uses `cycle-dev` / `cycle-ec2`.

## What is sent

- Unhandled exceptions and **5xx** request failures (API FastAPI/Starlette integrations).
- Structlog events at level ≥ **error** (processor after redaction — LoggingIntegration alone sees nothing because structlog prints to stdout).
- Explicit ops captures:
  - NEO / SSI **login failure** (fingerprint `neo-login` / `ssi-login`)
  - Stream **STREAM_STALE** watchdog (failed to recover within `stream_stale_sec`; fingerprint `stream-stale`) — **not** routine GAP/reconnect
  - Cycle **stage failure** (fingerprint `cycle`, stage, date)

## What is **not** sent

- **API only:** expected domain outcomes — `409 DUPLICATE_PRETRADE`, risk gate `REJECT`, **all 4xx** validation / client errors. Collector/cycle report all errors (including 401 handshake).
- Routine GAP / successful reconnect noise.
- Session Replay (disabled; if ever enabled, web must use `maskAllText` / equivalent).
- Default PII (`send_default_pii=False`).
- Local variables in stack frames (`include_local_variables=False`).

## Scrubbing

SDK `EventScrubber(recursive=True)` with denylist extended by:

`token`, `access_token`, `refresh_token`, `consumer_id`, `consumer_secret`, `private_key`, `otp`, `password`, `account`, `account_no`, `pin` (plus auth header / API-key aliases).

Key match is **exact** on normalized key (`lowercase`, `-` → `_`) — not substring (`total_amount` stays).

`before_send` / `before_breadcrumb` additionally:

- strip **URL query strings** on `http(s)://` and `ws(s)://` substrings
- redact `token=…` assignments and JSON/repr forms (`"access_token": "…"`, `'password': '…'`)
- **value registry:** live secrets from Settings (NEO/SSI credentials, `UC_API_KEY`) plus tokens registered on login/refresh — every exact occurrence → `<REDACTED>`

Unit proof: `tests/unit/common/test_sentry_scrub.py`, `web/src/sentry.test.ts`.

## Owner self-test

With a real DSN set for the target (never commit it):

```bash
uv run python -m undercurrent.common.sentry_selftest --target api
uv run python -m undercurrent.common.sentry_selftest --target cycle
uv run python -m undercurrent.common.sentry_selftest --target collector
```

Sends **one** exception whose message embeds `token=FAKE…`, `"access_token": "FAKE…"`, and `wss://…?token=FAKE`. Confirm the Sentry UI shows only `<REDACTED>` / query-stripped URLs.

## Code entry points

| Surface | Init |
|---------|------|
| API | `init_api_sentry` in `api/main.py` `create_app` |
| Collector | `init_sentry(..., server_name="collector-ec2")` in `collector/main.py` |
| Cycle | `init_sentry` in `cycle/runner.py` `main` |
| Web | `@sentry/react` in `web/src/sentry.ts` (imported from `main.tsx`) |

Shared logic: `src/undercurrent/common/sentry_setup.py`.
