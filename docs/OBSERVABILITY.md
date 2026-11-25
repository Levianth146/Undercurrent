# Observability — Sentry (F010)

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
`release` = `git rev-parse --short HEAD` (or `unknown`).

Fixed `server_name`: `collector-ec2` (collector), `api-dev` (API). Cycle uses `cycle-dev` / `cycle-ec2`.

## What is sent

- Unhandled exceptions and 5xx request failures (API FastAPI/Starlette integrations).
- Process crashes / `capture_exception` if called explicitly.

## What is **not** sent

- Expected domain outcomes: `409 DUPLICATE_PRETRADE`, risk gate `REJECT` messages, **all 4xx** validation / client errors (`RequestValidationError`, FastAPI `HTTPException` 400–499).
- Session Replay (disabled; if ever enabled, web must use `maskAllText` / equivalent).
- Default PII (`send_default_pii=False`).
- Local variables in stack frames (`include_local_variables=False`).

## Scrubbing

SDK `EventScrubber(recursive=True)` with denylist extended by:

`token`, `access_token`, `refresh_token`, `consumer_id`, `consumer_secret`, `private_key`, `otp`, `password`, `account`, `account_no`, `pin` (plus common auth header / API-key aliases).

`before_send` / `before_breadcrumb` additionally:

- strip **URL query strings**
- redact any value whose key matches the denylist
- redact `token=…` / `account=…`-style assignments and `Authorization: Bearer …` in free text

Unit proof: `tests/unit/common/test_sentry_scrub.py`.

## Code entry points

| Surface | Init |
|---------|------|
| API | `init_api_sentry` in `api/main.py` `create_app` |
| Collector | `init_sentry(..., server_name="collector-ec2")` in `collector/main.py` |
| Cycle | `init_sentry` in `cycle/runner.py` `main` |
| Web | `@sentry/react` in `web/src/sentry.ts` (imported from `main.tsx`) |

Shared logic: `src/undercurrent/common/sentry_setup.py`.
