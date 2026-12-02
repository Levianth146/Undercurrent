# Backlog · Việc tồn đọng

**🇬🇧 At a glance.** Deferred work, each item with the evidence that motivated it and the feature that should absorb it. This list is the honest "what is not done yet" companion to [`LIMITATIONS.en.md`](LIMITATIONS.en.md). Items are numbered so other documents can cite them (for example item 10, the lock gate's silent input drift, is cited in [`ARCHITECTURE.en.md`](ARCHITECTURE.en.md#11-locking-results-with-hashes)).

**🇻🇳 Tóm tắt.** Các việc hoãn lại, mỗi mục kèm bằng chứng và tính năng sẽ tiếp nhận nó. Danh sách này là phần "chưa làm gì" trung thực đi kèm [`LIMITATIONS.md`](LIMITATIONS.md). Các mục được đánh số để tài liệu khác trích dẫn (ví dụ mục 10, cổng khoá không báo thay đổi đầu vào âm thầm, được trích trong [`ARCHITECTURE.md`](ARCHITECTURE.md#11-khoá-kết-quả-bằng-băm)).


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
| 10 | `verify_locks` must report input changes even when output hashes are unchanged (silent input drift): it compares the per-day `inputs` blocks only after a hash mismatch | 2026-12-01 FPT rebase: `adv_sigma_window_hash` changed on all 8 locked days, only 17/19/20/25-11 reported; same gap in the 2026-11-28 inputs-only update (docs/locks/baseline.md) | lock gate follow-up |
| 11 | Investigate FPT 12 alerts on 30/11 vs 4–7 per day on 23–27/11 (cause not examined) | 2026-12-01 re-lock: first run of 2026-11-30 (docs/locks/baseline.md) | F004 follow-up |
