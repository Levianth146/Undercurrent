# EC2 ops (F001 collector)

- Elastic IP must match NEO whitelist; chrony synced.
- Copy `.env` (never commit). `APP_MODE=LIVE`.
- Unit does **not** use `EnvironmentFile=` — pydantic-settings loads `.env` from
  `WorkingDirectory` (avoids systemd mishandling inline `#` comments).
- `uv sync` then enable `undercurrent-collector.service`.
- `make health` / `make health -- --cont` during CONT.
- Bronze under `BRONZE_DIR`; sync off-box nightly (rsync/S3) — packaging only.
- SSI history is **not** F001 (`013-ssi-history-backfill`).

## Deploy with next F001 (market_rules + stream_stale)

Ship together on the next collector deploy:

1. `configs/market_rules.yaml` — includes `2026-11-24` (Ngày Văn hóa Việt Nam).
   Engine `config_hash` **omits** the holidays list; adding a holiday does not
   invalidate past sessions. Cycle prints `SKIPPED_NON_TRADING` for holidays;
   health must not report GAP/STREAM_STALE on holidays/BREAK.
2. `configs/dq.yaml` — `stream_stale_sec` (default 30). Not part of the engine
   config hash. `health_cli` reports `streaming=false` + `STREAM_STALE` when
   phase ∈ {ATO, CONT, ATC} on a trading day and `now − last_recv_ts > stream_stale_sec`.
   Collector forces reconnect after `2 × stream_stale_sec`.

## Public read-only API (v0)

Runbook: `docs/DEPLOY.md`. Files here: `docker-compose.public.yml` (database),
`undercurrent-api.service`, `cloudflared/` (tunnel unit, config template, renderer),
`undercurrent-collector.service.d-priority.conf` (owner applies), `api.env.example`,
`smoke_public.py`.
