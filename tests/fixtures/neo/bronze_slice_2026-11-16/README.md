# NEO bronze slice 2026-11-16 (~1.3 MB)

Real NEO bronze under `NEO/`:

- `09:14:55`–`09:15:12` ATO→LO transition (`marketSession`, `stockInfo` / type-2)
- `09:20:00`–`09:20:04` including one `rest_snapshot` with `openInterest`

**Ingest note:** `_conn-08.jsonl.zst` may contain a legacy `payload_json` stored as a
Python `repr` string. F002 ingest **skips `_conn` topics** (or tolerates non-dict
payloads) and must not fail the run.
