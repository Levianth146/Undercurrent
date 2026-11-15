# EC2 ops (F001 collector)

- Elastic IP must match NEO whitelist; chrony synced.
- Copy `.env` (never commit). `APP_MODE=LIVE`.
- Unit does **not** use `EnvironmentFile=` — pydantic-settings loads `.env` from
  `WorkingDirectory` (avoids systemd mishandling inline `#` comments).
- `uv sync` then enable `undercurrent-collector.service`.
- `make health` / `make health -- --cont` during CONT.
- Bronze under `BRONZE_DIR`; sync off-box nightly (rsync/S3) — packaging only.
- SSI history is **not** F001 (`013-ssi-history-backfill`).
