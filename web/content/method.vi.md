# Phương pháp & giới hạn

Công cụ phân tích học thuật, không phải khuyến nghị đầu tư.

## Ba câu hỏi sản phẩm

Undercurrent (Mạch Ngầm) trả lời ba câu hỏi thực thi và cấu trúc thị trường Việt Nam:

- **A — Foreign Flow Radar:** Dòng nước ngoài có đang tích lũy hoặc phân phối **âm thầm** hay không? Tín hiệu từ $\Delta NFV$ theo bar, z-score robust và CUSUM hai chiều.
- **B — Book Integrity:** Sổ lệnh L3 có phải **bẫy thanh khoản** (tường lớn rồi kéo) không? Ảo sổ lệnh, net pull, sự kiện wall và độ phục hồi $\tau$ sau sweep.
- **C — Pre-trade Impact & Limit Gate:** Mua/bán notional $N$ VND **bây giờ** tốn bao nhiêu (bps), mất bao lâu với participation $\rho$, và có vi phạm hạn mức mô phỏng không?

Mọi số liệu analytics/alert/risk/execution lấy từ **NEO** làm nguồn chính; SSI chỉ bổ sung lịch sử ngày và đối soát.

## Nguồn dữ liệu & pipeline

```
NEO WebSocket/REST (realtime)
  → bronze (nguyên bản, run_id)
  → silver (chuẩn hóa tick, qty, phase)
  → engine replay / live (đồng hồ sự kiện)
  → API → console
```

- **NEO:** snapshot `stockInfo` (3 mức bid/ask), giao dịch tích lũy, dòng NN; timezone lưu `timestamptz`, `session_date` theo `Asia/Ho_Chi_Minh`.
- **SSI FastConnect:** `ref.daily_bar` (ADV20, $\sigma_d$, NFV ngày hoàn tất), reference; không thay NEO khi thiếu intraday.
- **Định tính replay:** engine chỉ đọc thời gian từ luồng sự kiện; cùng bronze + `config_hash` → cùng đầu ra (hash kiểm chứng trên API).
- **Baseline:** chỉ phiên **trước** (`d' < d`); warmup khi ít hơn {{analytics.baseline.min_sessions}} phiên (pool toàn slot, cờ `WARMUP_BASELINE`).

## Module A — Foreign Flow Radar

**Luồng giá trị nước ngoài theo bar** (FORMULAS §A1–§A3):

- $\Delta NFV_b = \Delta FB_b - \Delta FS_b$ (VND), từ chênh lệch khối lượng NN tích lũy × VWAP interval, không dùng trực tiếp field giá trị NN dao động trên wire.
- **Robust z:** $z_A = (\Delta NFV - \mathrm{median}) / \mathrm{scale}$, với $\mathrm{scale} = \max(1.4826\cdot\mathrm{MAD}, \mathrm{IQR}/1.349, s_{\mathrm{floor}})$; sàn tỷ lệ $s_{\mathrm{floor}} = {{analytics.foreign_flow.s_floor_vnd}}$ VND.
- **Spike thông tin:** $|z_A| \ge {{analytics.foreign_flow.spike_z}}$ (không cần CUSUM).

**CUSUM** (§A4, reset đầu phiên, winsorize $|z| \le {{analytics.foreign_flow.cusum.z_clip}}$):

- $S^+_b = \max(0, S^+_{b-1} + \tilde z_b - k)$, $S^-_b$ đối xứng; $k = {{analytics.foreign_flow.cusum.k}}$, ngưỡng chạy $h = {{analytics.foreign_flow.cusum.h}}$.
- Tích lũy khi $S^+ > h$, phân phối khi $S^- > h$.

**Phân loại** (§A6): STEALTH vs AGGRESSIVE (theo $|R_{run}|$ so với $c\cdot\sigma_{run}$, $c = {{analytics.foreign_flow.stealth_c}}$), foreign share $\ge {{analytics.foreign_flow.fshare_min_pct}}$ (pct), `FLOW_SPIKE` khi chỉ vượt z.

**Warmup / chất lượng:** bar `no_trade` vẫn là quan sát; `FEED_GAP`/`PARTIAL` bỏ qua CUSUM; dưới {{analytics.baseline.min_points}} điểm baseline → `INSUFFICIENT_BASELINE`; cooldown alert {{analytics.foreign_flow.cooldown_min}} phút.

## Module B — Book Integrity

**Ảo sổ lệnh** (§B5): gán khớp lệnh vào mức giá đối diện trên sổ ảo $V$ (NEO thường cập nhật trade trước book 1–3 frame); hủy = phần biến mất không giải thích bởi khớp.

- **Net pull / wall** (§B8): mức có size $\ge$ pct{{analytics.book.wall_size_pct}} của phân phối kích thước mức, xuất hiện $\ge$ {{analytics.book.wall_min_snapshots}} snapshot liên tiếp; pull trong {{analytics.book.pull_max_seconds}} s nếu net hủy $\ge$ {{analytics.book.pull_removed_frac}} lần size ban đầu.
- **STALE_BOOK** (§B8a): snapshot A→B→A trong $\le$ {{analytics.book.stale_book_max_sec}} s — loại khỏi delta sổ, tránh flicker replica.
- **Hủy / trap** (§B10–§B11): `THIN_BOOK` khi depth pct $\le$ {{analytics.book.thin_book_depth_pct}} và spread $\ge$ {{analytics.book.thin_book_spread_ticks}} tick; `LIQUIDITY_TRAP` khi $\ge$ {{analytics.book.trap_min_pulls}} pull và $z_{CR} \ge {{analytics.book.trap_cancel_z}}$ trong cửa sổ {{analytics.book.trap_window_min}} phút.
- **Resilience** (§B9): sau sweep L1, $\tau$ = giây đến khi spread và queue L1 phục hồi $\ge$ {{analytics.book.resilience_recovery_frac}} tiền-sweep; censored {{analytics.book.resilience_censor_sec}} s.

*Giới hạn:* chỉ 3 mức hiển thị; không iceberg; depth ngoài cửa sổ không quan sát được.

## Module C — Pre-trade & Limit Gate

**Walk L1–L3** (§C2): khớp tối đa trên 3 mức ask (mua) / bid (bán); báo `cost_vis_bps`, phần không khớp trên sổ.

**Impact căn bậc hai** (§C3): $I_{\mathrm{bps}}(Q;\kappa) = 0.5\cdot\mathrm{spread\_bps} + \kappa \cdot \sigma_d \cdot \sqrt{Q/\mathrm{ADV20}} \cdot 10^4$, báo dải $\kappa \in [{{limits.impact_kappa}}]$.

**Lịch** (§C5): participation mặc định $\rho = {{limits.participation_rate}}$; EV(slot) từ baseline volume 1 phút, fallback ADV20/225.

**Kiểm tra hạn mức** (`configs/limits.yaml`, §C6):

| Kiểm tra | Ngưỡng (warn / reject) |
|----------|-------------------------|
| Notional đơn | {{limits.order_notional_max_vnd}} VND |
| Participation vs ADV20 | {{limits.participation_adv}} |
| Trọng số danh mục sau lệnh | {{limits.post_trade_weight}} |
| HHI | {{limits.post_trade_hhi}} |
| Top-3 | {{limits.post_trade_top3}} |
| Ngày thanh khoản (LD) | {{limits.liquidity_days}} |

Ngữ cảnh sổ: pull trong 5 phút trước `as_of` → `VISIBLE_DEPTH_UNRELIABLE` (cờ, không haircut).

## Mô phỏng & TCA

- Lệnh người dùng **chỉ mô phỏng** (`is_simulated`); không gọi endpoint đặt/hủy NEO thật.
- Fill taker trên luồng accepted, participation theo $\rho$ và `rho_portfolio = {{limits.rho_portfolio}}`; đi bộ ảo sổ §B5; từ chối thanh khoản ảo → `PHANTOM_REFUSED`.
- **TCA:** IS, Delay, Arrival, Fee bps; so sánh IS thực với dải impact §C.
- **Open-loop bias:** replay không phản hồi giá thị trường — IS thực thiếu permanent impact, thường **lệch thấp** so với forecast căn bậc hai (§S).

## Kiểm tra chất lượng dữ liệu

- Sổ chéo/khóa (`CROSSED_OR_LOCKED_BOOK`), off-tick, lệch band, reset tích lũy (`CUM_RESET`).
- `STALE_REGRESS`, dedup frame, `STALE_BOOK`, khoảng `FEED_GAP`.
- DQ latency EXCHANGE→recv, completeness phiên; degraded → hiển thị trên envelope API (OK / DEGRADED / STALE / NO_DATA).

## Giới hạn đã biết

1. **Sổ 3 mức** snapshot, không order-by-order; không thấy iceberg.
2. **Lịch sử intraday** có sẵn từ khoảng **16/11/2026** trên fixture/demo; baseline dài hạn phụ thuộc SSI T+1.
3. **SSI lag** cho bar ngày, $\sigma_d$, ADV20 — không dùng thay thế NEO intraday.
4. **Warmup** đầu vòng đời symbol / ít phiên sạch: alert cap INFO, baseline pooled.
5. Gán khớp–mức giá **xấp xỉ** khi VWAP nằm ngoài spread hoặc lệch tick (`AMBIGUOUS_EXEC`).

## Thuật ngữ

| Thuật ngữ | Ý nghĩa |
|-----------|---------|
| $\Delta NFV$ | Chênh lướng mua−bán nước ngoài theo bar (VND) |
| OBI | Order book imbalance $(D_{bid}-D_{ask})/(D_{bid}+D_{ask})$ |
| OFI | Order flow imbalance Cont–Kukanov–Stoikov trên L1–L3 |
| ADV20 | Trung bình giá trị khớp 20 phiên (SSI) |
| $\sigma_d$ | Độ lệch log-return ngày (adjusted, SSI) |
| CUSUM | Tích lũy lệch chuẩn hóa hai chiều trên $z_A$ |
| IS | Implementation shortfall so với giá quyết định |

## Miễn trừ

**Công cụ phân tích học thuật, không phải khuyến nghị đầu tư.** Kết quả phụ thuộc chất lượng feed NEO, giả định mô hình và cấu hình ngưỡng tại thời điểm chạy. Không đặt lệnh thật trên thị trường.