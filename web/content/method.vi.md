# Undercurrent — Mạch Ngầm

## 1. Giới thiệu

**Đọc dòng chảy ngầm của thị trường cổ phiếu Việt Nam** — không chỉ giá và khối lượng
tổng hợp trên bảng giá thường.

> Cùng một màn hình, bạn thấy dòng nước ngoài tích lũy âm thầm, tường thanh khoản biến
> mất, và chi phí thực của một lệnh lớn trước khi bấm gửi.

Dữ liệu demo hiện có:

- **6 phiên giao dịch** liên tiếp **2026-11-16 … 2026-11-23** (nghỉ cuối tuần;
  **24/11** là ngày nghỉ lễ, không có phiên).
- **~1,2–1,9 triệu frame/ngày** trên mã cơ sở (phiên **18/11**: ingest =
  **1 541 234** frame).
- **32 mã** HOSE/HNX cộng **VN30F** (phái sinh có sổ, không kích hoạt bẫy §B11).

Mọi số analytics, alert, risk và execution lấy từ **NEO**; SSI chỉ bổ sung bar ngày
và đối soát — không thay thế intraday khi thiếu feed.

## 2. Vấn đề

Bảng giá retail cho bạn **giá, khối lượng và ba mức sổ** — đủ để vào lệnh nhỏ, không
đủ để quản lý rủi ro cấu trúc.

> Ba khoảng trống lặp lại trên desk: dòng NN **chìm trong tổng**, tường bid/ask **biến
> mất trước khi khớp**, và **slippage** của lệnh lớn so với giá quyết định.

1. **Luồng nước ngoài** — mua/bán NN báo cộng dồn; một đợt tích lũy nhiều phiên có thể
   nằm dưới ngưỡng “một cục” trên màn hình.
2. **Thanh khoản ảo** — mức size lớn ở L1–L3 rồi **rút** (PULL) hoặc **dời giá** (REPRICE)
   trong vài giây; bảng giá vẫn “đẹp” cho đến khi bạn đánh taker.
3. **Chi phí thực thi** — notional hàng chục tỷ cần **impact**, lịch **participation** ρ,
   và kiểm tra hạn mức — không có trên bảng giá.

Undercurrent gom ba vấn đề đó thành ba module (A, B, C) cộng **mô phỏng & TCA** để so
sánh dự báo với thực tế replay.

## 3. Ba câu hỏi → ba module (+ Mô phỏng & TCA)

**A — Foreign Flow Radar** — Dòng nước ngoài có đang **tích lũy hoặc phân phối âm thầm**
không? Xếp hạng theo bar với $\Delta NFV$, robust $z_A$ và CUSUM hai chiều.

**B — Book Integrity** — Sổ L3 có phải **bẫy thanh khoản** (tường lớn rồi kéo) không?
Sổ ảo, sự kiện **PULL** / **REPRICE**, thin book và dấu hiệu trap.

**C — Pre-trade Impact & Limit Gate** — Mua/bán **$N$ VND bây giờ** tốn bao nhiêu (bps),
mất bao lâu với ρ mặc định, và danh mục mô phỏng có vượt hạn mức không?

**Mô phỏng & TCA** — Lệnh chỉ **mô phỏng** (`is_simulated`); không gọi endpoint đặt/hủy
NEO. So **implementation shortfall (IS)** thực với dải impact trước giao dịch.

## 4. Từ tick đến nhận định

```
 0  NEO WebSocket/REST  +  SSI FastConnect (T+1)
         |
 1  bronze — nguyên bản theo run_id, hash kiểm chứng
         |
 2  silver — tick/qty/phase chuẩn hóa, DQ flags
         |
 3  engine — module A / B / C trên đồng hồ sự kiện
         |
 4  exec — mô phỏng fill + TCA (open-loop replay)
         |
 5  API /v1 — envelope chất lượng + config_hash
         |
 6  console — Foreign Radar, Book Terrain, Pre-trade, báo cáo TCA
```

**0 — Nguồn:** NEO là nguồn sự thật intraday; SSI chỉ `ref.daily_bar` (ADV20, $\sigma_d$)
và reference — không lấp chỗ trống NEO một cách im lặng.

**1 — Bronze:** Lưu payload thô để **replay tái lập**; cùng bronze + cùng config → cùng
hash metric (xem `docs/locks`).

**2 — Silver:** Chuẩn hóa đơn vị VND/cp, `session_date` Asia/Ho_Chi_Minh; gắn cờ DQ
(`STALE_BOOK`, `FEED_GAP`, …).

**3 — Engine:** Không gọi `datetime.now()`; mọi metric tại $t$ chỉ dùng dữ liệu $\le t$;
baseline chỉ từ phiên **trước** (`d' < d`).

**4 — Exec:** Khớp trên luồng accepted với ρ; từ chối thanh khoản ảo (`PHANTOM_REFUSED`);
TCA báo IS, delay, phí.

**5 — API:** Mỗi response kèm `OK` / `DEGRADED` / `NO_DATA` / `FAILED`, `run_id`,
`config_hash`.

**6 — Console:** Hiển thị giải thích alert — không tính lại công thức phía client.

> **Đảm bảo:** đồng hồ sự kiện, không look-ahead, không đặt lệnh thật — chỉ đọc thị
> trường và mô phỏng.

## 5. Module A — Foreign Flow Radar

**Câu hỏi:** Có dấu hiệu nước ngoài **mua chậm, liên tục** (STEALTH) thay vì một cục
aggressive không?

**Trực giác:** Mỗi bar 1 phút, lấy $\Delta NFV$ từ chênh lệch khối NN tích lũy × VWAP
bar — không dùng field giá trị NN nhảy lung tung trên wire. Chuỗi lệch dương kéo dài
làm CUSUM $S^+$ vượt $h$.

**Cách hoạt động (tóm tắt):**

1. Tính $\Delta NFV_b$ và robust $z_A$ so với baseline phiên trước.
2. Winsorize và cập nhật CUSUM $S^+$, $S^-$ (reset đầu phiên).
3. Phân loại STEALTH vs AGGRESSIVE; cooldown alert trừ khi leo severity.

**Ví dụ thực — VPB, STEALTH_ACCUMULATION:** Phiên **2026-11-18**, **14:24** ICT —
$z_A \approx +112{,}09$, $\Delta NFV \approx +5{,}57$ tỷ VND, chạy CUSUM **$h = 4$**
bar. Đây là tích lũy âm thầm: $|R_{run}|$ nhỏ so với cửa sổ aggressive nhưng $S^+$ đã
vượt ngưỡng.

**Đọc trên Foreign Radar:** Hàng VPB lên tier STEALTH; chart $\Delta NFV$ dương liên
tiếp; badge `STEALTH_ACCUMULATION`; so $z_A$ với đường baseline median/MAD. Cooldown
không chặn nếu cùng hướng chuyển lên AGGRESSIVE.

**Giới hạn:** Thiếu dưới {{analytics.baseline.min_sessions}} phiên sạch → warmup pooled;
`FEED_GAP`/`PARTIAL` bỏ qua bar trong CUSUM; spike chỉ z không có CUSUM = `FLOW_SPIKE`.

<details>
<summary>Chi tiết kỹ thuật</summary>

FORMULAS §A1–§A6: $\Delta NFV_b = \Delta FB_b - \Delta FS_b$;

$$z_A = \frac{\Delta NFV - \mathrm{median}}{\mathrm{scale}},\quad
\mathrm{scale} = \max(1.4826\cdot\mathrm{MAD},\mathrm{IQR}/1.349,s_{\mathrm{floor}})$$

$s_{\mathrm{floor}} = {{analytics.foreign_flow.s_floor_vnd}}$ VND; spike $|z_A| \ge
{{analytics.foreign_flow.spike_z}}$.

CUSUM (§A4): $k = {{analytics.foreign_flow.cusum.k}}$, $h =
{{analytics.foreign_flow.cusum.h}}$, clip $|z| \le
{{analytics.foreign_flow.cusum.z_clip}}$.

STEALTH: $|R_{run}| \le c\cdot\sigma_{run}$, $c = {{analytics.foreign_flow.stealth_c}}$;
foreign share $\ge {{analytics.foreign_flow.fshare_min_pct}}$ (pct). Cooldown
{{analytics.foreign_flow.cooldown_min}} phút.

</details>

## 6. Module B — Book Integrity

**Câu hỏi:** Mức giá đang nhìn có phải **tường thật** hay **ảnh** sắp bị kéo?

**Trực giác:** Engine giữ **sổ ảo** $V$: khớp trừ depth, phần biến mất không giải thích
bởi khớp = hủy. Tường ( **wall** ) là mức size lớn bền vững; nếu gross drop không đi
cùng REPRICE sang mức tích cực hơn → **PULL**.

**Cách hoạt động (tóm tắt):**

1. Gán khớp vào mức đối diện trên $V$ (trade thường sớm hơn book 1–3 frame).
2. Arm wall khi size ≥ pct{{analytics.book.wall_size_pct}} và đủ snapshot/age.
3. Trong {{analytics.book.pull_max_seconds}} s: REPRICE trước, PULL trên phần còn lại.
4. Tag `at_touch` khi wall nằm tại giá tốt nhất; STALE_BOOK loại flicker A→B→A.

**Ví dụ PULL — VHM:** **2026-11-23** **11:17:30**, ASK **60 600** — **net_cancel**
**201 900** cp trên **wall_qty_t0** **228 200** cp (~88% gross drop, không có
REPRICE đủ frac). Console Book Terrain: sự kiện PULL màu cảnh báo; cột `net_cancel`
là phần “rút” không giải thích bởi khớp hay dời giá.

**Ví dụ REPRICE (không phải bẫy) — FPT:** BID **44 150** lúc **10:12:53** — qty dịch
sang **44 200**, **moved_qty** **104 900** cp; `cancelled_net` nhỏ vì phần lớn là **dời
giá tích cực**, không phải phantom pull.

**Đọc trên console:** PULL = 「rút lệnh / bẫy thanh khoản」; REPRICE = 「dời giá tích
cực」; `at_touch` nhấn mạnh rủi ro tại L1. Pull gần pre-trade → cờ
`VISIBLE_DEPTH_UNRELIABLE` (không haircut tự động).

**Giới hạn:** Chỉ **3 mức** NEO; không iceberg; §B8.4 **MULTI_LEVEL_PULL** thử nghiệm
(tắt mặc định) — không đưa vào trap §B11.

<details>
<summary>Chi tiết kỹ thuật</summary>

FORMULAS §B5–§B11: wall persistence {{analytics.book.wall_min_snapshots}} snapshot,
`pull_removed_frac` = {{analytics.book.pull_removed_frac}},
`reprice_moved_frac` mặc định 0.50 (REPRICE và PULL loại trừ nhau).

STALE_BOOK §B8a: A→B→A trong $\le$ {{analytics.book.stale_book_max_sec}} s.

Trap `LIQUIDITY_TRAP`: $\ge$ {{analytics.book.trap_min_pulls}} pull và $z_{CR} \ge
{{analytics.book.trap_cancel_z}}$ trong {{analytics.book.trap_window_min}} phút.

Resilience $\tau$: phục hồi $\ge$ {{analytics.book.resilience_recovery_frac}} tiền-sweep;
censored {{analytics.book.resilience_censor_sec}} s.

</details>

## 7. Module C — Pre-trade Impact & Limit Gate

**Câu hỏi:** Nếu đặt **$N$ VND** ngay bây giờ, **impact** bao nhiêu bps, lịch khớp
bao lâu, và cổng hạn mức có **reject** không?

**Trực giác:** Đi bộ **L1–L3** trên sổ hiện tại cho `cost_vis_bps`; model căn bậc hai
trên ADV20 và $\sigma_d$ cho dải forecast; gate so với `configs/limits.yaml`.

**Cách hoạt động (tóm tắt):**

1. `as_of` = thời điểm snapshot; walk ask (mua) / bid (bán) tối đa 3 mức.
2. Impact $I_{\mathrm{bps}}(Q;\kappa)$ với $\kappa \in [{{limits.impact_kappa}}]$.
3. Lịch slot với $\rho = {{limits.participation_rate}}$; EV volume từ baseline 1 phút.
4. Kiểm tra notional, participation ADV, trọng số, HHI, top-3, liquidity days.

**Ví dụ TCA — lệnh 42 VIC 10 tỷ:** **IS thực 14,01 bps** so với forecast pre-trade
`impact_bps` **[16,18 – 30,35]** bps (cùng bronze/config trong lock). IS **thấp hơn**
mid forecast — điển hình **open-loop**: replay không đẩy giá sau lệnh mô phỏng.

**Đọc trên console:** Pre-trade band và cờ limit; sau sim, TCA table: IS, delay,
arrival, fee; so sánh IS với dải impact §C.

**Cơ chế mô phỏng (4 bước):**

1. Tính **pretrade** (impact + cổng hạn mức) tại `as_of`.
2. **Đặt lệnh** mô phỏng — không gửi ra thị trường.
3. **Khớp theo $\rho$** trên sổ ảo khi REPLAY (cycle) hoặc LIVE.
4. **TCA** so với dải dự báo (IS, fee, refused_*).

**Giới hạn:** Chỉ depth **quan sát được**; pull 5 phút trước `as_of` → depth không tin
cậy; ADV20/$\sigma_d$ **T+1 SSI** — có độ trễ.

<details>
<summary>Chi tiết kỹ thuật</summary>

FORMULAS §C2–§C6:

$$I_{\mathrm{bps}}(Q;\kappa) = 0.5\cdot\mathrm{spread\_bps} + \kappa \cdot \sigma_d
\cdot \sqrt{Q/\mathrm{ADV20}} \cdot 10^4$$

| Kiểm tra | Ngưỡng |
|----------|--------|
| Notional đơn | {{limits.order_notional_max_vnd}} VND |
| Participation vs ADV20 | {{limits.participation_adv}} |
| Trọng số sau lệnh | {{limits.post_trade_weight}} |
| HHI | {{limits.post_trade_hhi}} |
| Top-3 | {{limits.post_trade_top3}} |
| Liquidity days | {{limits.liquidity_days}} |

Sim: `rho_portfolio` = {{limits.rho_portfolio}}; §S open-loop bias — IS thường lệch
**thấp** so với forecast permanent impact.

</details>

## 8. Tin cậy

> **Tái lập:** cùng file bronze + cùng `config_hash` → cùng `metrics_alerts_hash`,
> `tca_hash` — giá trị khóa trong `docs/locks/hashes_lock.json` và ghi chú
> `docs/locks/baseline.md`.

- **DQ intraday:** crossed/locked book, off-tick, `CUM_RESET`, dedup frame,
  `STALE_REGRESS`, `FEED_GAP`, độ trễ EXCHANGE→recv.
- **Envelope API:**
  - **OK** — feed đủ cho metric yêu cầu.
  - **DEGRADED** — vẫn hiển thị nhưng có cờ (warmup, thin book, partial session, …).
  - **NO_DATA** — không có bronze/snapshot cho `as_of`.
  - **FAILED** — pipeline/DQ chặn tin cậy số (không suy diễn im lặng).

Console luôn hiện `run_id`, `config_hash` và trạng thái chất lượng — không ẩn khi xấu.

## 9. Giới hạn trung thực

1. **Sổ NEO 3 mức** — snapshot, không order-by-order; không thấy iceberg hay depth ngoài
   cửa sổ.
2. **Lịch sử intraday** demo từ **16/11/2026**; baseline dài phụ thuộc SSI ngày.
3. **STALE_BOOK / echo / level-shift** — guard giảm false PULL nhưng không triệt spoof.
4. **MULTI_LEVEL_PULL** — thử nghiệm, **tắt** mặc định; không feed trap §B11.
5. **Mô phỏng open-loop** — thiên lệch IS thấp vs forecast căn bậc hai.
6. **SSI** — ADV20, $\sigma_d$, NFV ngày hoàn tất; không thay NEO realtime.

> Chúng tôi ghi rõ những giới hạn này trên UI và trong lock — không bán “alpha chắc
> chắn”.

## 10. Thuật ngữ & miễn trừ

| Thuật ngữ | Ý nghĩa ngắn |
|-----------|----------------|
| **PULL** | Rút lệnh — gross drop tại mức wall không giải thích bởi REPRICE/khớp |
| **REPRICE** | Dời giá tích cực — qty xuất hiện ở mức tốt hơn cùng phía |
| **wall** | Mức size lớn bền (pct{{analytics.book.wall_size_pct}}) đủ tuổi/snapshot |
| **at_touch** | Wall tại L1 / giá tốt nhất lúc $t_0$ |
| **IS** | Implementation shortfall so với giá quyết định (bps) |
| **ρ** | Tỷ lệ participation so với volume kỳ vọng |
| **ADV20** | Trung bình giá trị khớp 20 phiên (SSI) |
| **$\sigma_d$** | Độ lệch log-return ngày (SSI, adjusted) |
| **bronze / silver** | Tầng lưu thô / chuẩn hóa trước engine |

**Công cụ phân tích học thuật, không phải khuyến nghị đầu tư.** Kết quả phụ thuộc feed
NEO, giả định mô hình và ngưỡng tại thời điểm chạy. Không có lệnh thật trên thị trường.