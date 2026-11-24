# Backlog

Deferred items with evidence. Each item names the feature that should absorb it.
Move an item into that feature's spec input when running /speckit-specify; delete it here
once merged.

| # | Item | Evidence | Target |
|---|------|----------|--------|
| 1 | Silver foreign/future change-only writes (as-of reads) | 2026-11-19: 92.1% foreign rows and 65.5% future rows identical to the previous row; foreign on futures symbols ~880k rows/day | F010 (needs as-of reads in book_inspect + NEO↔SSI reconciliation) |
| 2 | batch_eval hang on full bronze replay when DB/bronze present | reports/perf/after.md (first perf pass) | F007 follow-up |
| 3 | Ingest decode 126 s/day | reports/perf/ingest_db_write.md | perf follow-up (optional) |
| 4 | F005 done criteria: 5th verified pull | 4/5 verified (2464, 3748, 101, 400); 2026-11-19 had 0 pulls | F005 close-out |
| 5 | Overview first-load RTT ~1.9 s (header clip for Chất lượng/Loại addressed in F009 r8) | report/figures/web (2026-11-20) | F009 polish |
| 6 | F011 validation/backtest: execution batch_eval over all sessions; event study for module A alerts (30m/EOD/next day vs controls); daily foreign-flow backtest on SSI ~400 sessions; module B as case studies | discussion 2026-11-20 | F011 |
| 8 | ~~Collector health_cli reports GAP during lunch BREAK~~ — closed: stream_stale_sec watchdog silent on BREAK/holiday/weekend (configs/dq.yaml; not in engine config_hash) | health_cli / collector | F001 |
| 9 | Refresh `configs/market_rules.yaml` holidays from the HOSE notice each December (do not put holidays in engine config_hash — fingerprint uses is_trading_day(D)) | yearly calendar | ops |
