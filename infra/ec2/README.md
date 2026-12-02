# EC2 ops (F001 collector)

**🇬🇧 At a glance.** Operations notes for the EC2 instance that runs the NEO **collector**: the Elastic IP must match the NEO whitelist, the clock must be synced (chrony), `.env` is copied by the owner and never committed, and the collector runs as a systemd unit (`undercurrent-collector.service`). `make health` checks it during trading hours. Bronze is synced off the box nightly. The public read-only API is documented in [`docs/DEPLOY.md`](../../docs/DEPLOY.md).

**🇻🇳 Tóm tắt.** Ghi chú vận hành cho máy EC2 chạy **collector** NEO: Elastic IP phải khớp danh sách IP cho phép của NEO, đồng hồ phải được đồng bộ (chrony), `.env` do chủ dự án chép vào và không bao giờ commit, collector chạy dưới dạng unit systemd (`undercurrent-collector.service`). `make health` kiểm tra trong giờ giao dịch. Bronze được đồng bộ ra khỏi máy hằng đêm. API công khai chỉ đọc được mô tả trong [`docs/DEPLOY.md`](../../docs/DEPLOY.md).

> The detailed notes below are in English. / Các ghi chú chi tiết bên dưới bằng tiếng Anh.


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
