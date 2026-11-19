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
