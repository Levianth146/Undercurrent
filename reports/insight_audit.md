# Insight audit — Round 19 A8

One insight layer: `src/undercurrent/api/insight/*.py`, consumed by every `quick_read`.
Every sentence must be derivable from numbers shown next to it (FORMULAS §A6 UI / §C / §S).

| Sentence type | Rule | Example (2026-11-19) | Invariant test |
|---|---|---|---|
| **Foreign class direction** | Label from CUSUM class only: ACCUMULATION → Tích lũy / mua; DISTRIBUTION → Phân phối / bán. Amount = ΣΔNFV over the **same CUSUM run window**. | VPB-style: `AGGRESSIVE_ACCUMULATION` → “mua ròng 3,68 tỷ”; if last 30 min sells, add “CUSUM tích lũy, nhưng 30 phút gần nhất bán ròng …” | `test_vpb_accumulation_not_sell_from_window_sign`, `test_class_direction_matches_label`, `test_alert_direction_consistent_across_sessions`, AlertsFeed `CUSUM accumulation keeps mua…` |
| **Foreign HDB stealth** | Same rule — never flip to bán from last-bar `dnfv_vnd` sign. | HDB `STEALTH_ACCUMULATION` → “mua ròng …” even if last bar negative | `test_hdb_stealth_accumulation_buy_wording`, AlertsFeed `HDB stealth accumulation…` |
| **Foreign conclusion ⊆ evidence ⊆ table** | Named symbols are the §A11-classed rows that lead the table; never cite unclassed ranks (VCB/BSR “—”). Evidence = same named set with S+/S−. | MSN classed → conclusion+evidence name MSN; VCB/BSR absent | `test_foreign_conclusion_subset_evidence_subset_table`, `test_foreign_ranking_named_in_quick_read`, `test_foreign_named_symbols_are_classed` |
| **Foreign evidence S±** | Evidence lists class label + S+ / S− / \|zA\| for each named symbol (vi decimal comma). | “**MSN** Tích lũy âm thầm (S+ 12,50, S− 0,00, …)” | `test_foreign_accumulation_template` |
| **Book LIQUIDITY_TRAP lead** | When a validated trap alert exists, conclusion leads with it (symbol, HH:MM, n pulls / 5 min). | VIC 09:59, 3 pulls/5 min | `test_book_liquidity_trap_leads` |
| **Book day PULL count** | `day_pull_count` = PULL only (REPRICE separate). No `⟨n⟩` glyphs. | “21 lần rút lệnh lớn trong phiên” | `test_book_counts_pull_only`, `test_book_pull_count_excludes_reprice` |
| **Book STALE** | Calm wording: feed resent prior state — filtered; not alarming. | “Sổ cũ … (feed gửi lại trạng thái cũ — đã lọc).” | `test_book_day_pulls_and_stale` |
| **Book events grid** | Default whole-day list; slot filter optional (`wholeDay` default true). Wall column i18n `col.wallQtyT0` = “Wall tại t0”. | Day grid lists all session PULLs | UI default in `BookPanel`; contract book filters |
| **Pretrade REJECT lead** | Lead with gate severity + decisive checks (weight first). Depth as **order ≈ N× visible**, never “lệnh chiếm x% sổ” when N≫1. Drop HHI when weight already rejects. | “REJECT: tỷ trọng … 58,3% > 30%; … lệnh ≈69× độ sâu hiển thị, cần ~47 phút ở ρ 0,10” | `test_pretrade_reject_leads_with_depth_mult`, `test_pretrade_depth_ratio_not_inverted` |
| **Pretrade cost surface** | §C3 impact is ρ-independent → surface is **impact × notional × time-of-day** (not ρ). Cost-curve axes labelled bps / phút. | Y = ToD slots; companion curve Y1=bps, Y2=phút | FORMULAS §C3 note; UI `PretradeCostSurface` / `PretradeCostCurve` |
| **TCA refused qty** | Refused = visible liquidity vanished at fill → extends duration, **not** unfilled residual. “Lý do từ chối” filled (PHANTOM_REFUSED …). | “13.800 cp … biến mất khi định khớp → kéo dài thời gian, không phải phần chưa khớp” | `test_order_detail_refused_and_peer` |
| **TCA gate recheck (43)** | PASS at submit · REJECT on recheck (weight-check bug fixed) in vi/en. | Order 43 evidence line | `test_order_detail_gate_recheck` |
| **TCA 42 vs 43** | Conclusion compares peer: below band vs inside band. | “So với lệnh #43: lệnh này thấp hơn dải, lệnh kia trong dải” | `test_order_detail_refused_and_peer` (peer wired in `get_order`) |
| **TCA IS vs band** | Conclusion = realized IS vs forecast band (trong / thấp hơn / cao hơn). | “Chi phí thực hiện 8,50 bps — trong dải 5,00–12,00 bps” | `test_order_detail_inside_band` |
| **Portfolio cash ledger** | Opening(D) = previous close; trades after in time order; “Chờ T+2” once per trade. Identity: opening(D)+Σflows(D)=opening(D+1). | 16: ~50,0 tỷ → 19: ~39,97 tỷ | `test_opening_plus_flows_equals_next_opening`, `test_opening_16_is_50bn_and_19_follows` |
| **Batch conclusion** | From data: low coverage → poorly calibrated; negative bias at ≥25 % ADV → over-forecast (bias = realized − forecast). Buckets labelled “% ADV”. Human run label, not filename. | “phủ 28% — mô hình hiệu chỉnh kém; bias −52,5 bps … dự báo cao hơn thực tế” | `test_batch_conclusion_coverage_and_bias_sign`, `test_human_run_label_not_filename`, `test_bucket_label_pct_adv` |
| **Overview Pha phiên** | Phase from `session_phase_at(slot)`, not last quote. | Slot 14:25 → Liên tục chiều | `market.py` slot clock (manual / e2e) |
| **Formatting** | vi decimal comma (−0,81 %, 20,03); thousands in DQ grid; no truncated headers at 1146×600; DQ issues once (table only). | MarketStrip chg %, DQ `toLocaleString`, blotter/portfolio `minWidth` | unit formatters + panel defaults |

## Module map

| Consumer | Insight entry |
|---|---|
| `foreign_quick_read` | `foreign_insight` + `class_direction` |
| Overview AlertsFeed Diễn giải | `alertExplainLine` (mirrors `explain_alert_direction`) |
| `book_quick_read` | `book_insight` |
| `pretrade_quick_read` | `pretrade_insight` |
| `order_detail_quick_read` | `order_detail_insight` |
| BatchEvalPanel | `batch_conclusion` / `human_run_label` via `/v1/batch-eval` |

## STOP

Interpretation correctness layer shipped; property/consistency tests listed above.
