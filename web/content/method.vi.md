# Undercurrent — Mạch Ngầm

## 1. Giới thiệu

**Đọc dòng chảy ngầm của thị trường cổ phiếu Việt Nam** — không chỉ giá và khối lượng
tổng hợp trên bảng giá thường.

> Cùng một màn hình, bạn thấy dòng nước ngoài tích lũy âm thầm, tường thanh khoản biến
> mất, và chi phí thực của một lệnh lớn trước khi bấm gửi.

Dữ liệu thử nghiệm (demo) hiện có:

- **6 phiên giao dịch** liên tiếp **2026-11-16 … 2026-11-23** (nghỉ cuối tuần;
  **24/11** là ngày nghỉ lễ, không có phiên).
- **~1,2–1,9 triệu khung/ngày** trên mã cơ sở (phiên **18/11**: khoảng **1,5 triệu** khung).
- **32 mã** HOSE/HNX cộng hợp đồng chỉ số (có sổ, không kích hoạt bẫy thanh khoản).

Mọi số phân tích, cảnh báo, rủi ro và thực thi lấy từ **NEO** (nguồn chính); **SSI**
(nguồn phụ) chỉ bổ sung nến (bar) ngày và đối soát — không thay thế dữ liệu trong ngày khi thiếu luồng dữ liệu.

## 2. Vấn đề

Bảng giá bán lẻ cho bạn **giá, khối lượng và ba mức sổ** — đủ để vào lệnh nhỏ, không
đủ để quản lý rủi ro cấu trúc.

> Ba khoảng trống lặp lại trên bàn làm việc: dòng nước ngoài **chìm trong tổng**, tường
> mua/bán **biến mất trước khi khớp**, và **độ lệch giá** của lệnh lớn so với giá quyết định.

1. **Luồng nước ngoài** — mua/bán báo cộng dồn; một đợt tích lũy nhiều phiên có thể
   nằm dưới ngưỡng “một cục” trên màn hình.
2. **Thanh khoản ảo** — khối lớn ở ba mức đầu rồi **rút** hoặc **dời giá** trong vài giây;
   bảng giá vẫn “đẹp” cho đến khi bạn đánh theo lệnh thị trường.
3. **Chi phí thực thi** — giá trị hàng chục tỷ cần ước lượng tác động giá, lịch tham gia
   khớp, và kiểm tra hạn mức — không có trên bảng giá.

Undercurrent gom ba vấn đề đó thành ba mô-đun cộng **mô phỏng** để so sánh dự báo với
thực tế khi phát lại phiên.

## 3. Ba câu hỏi → ba mô-đun (+ Mô phỏng)

**A — Theo dõi dòng ngoại** — Dòng nước ngoài có đang **tích lũy hoặc phân phối âm thầm**
không? Xếp hạng theo phút với chênh mua–bán ròng, điểm z vững và bộ đếm hai chiều.

**B — Toàn vẹn sổ** — Sổ ba mức có phải **bẫy thanh khoản** (tường lớn rồi kéo) không?
Sổ ảo, sự kiện rút / dời giá, sổ mỏng và dấu hiệu bẫy.

**C — Tác động trước lệnh & cổng hạn mức** — Mua/bán **một số tiền lớn ngay bây giờ**
tốn bao nhiêu (điểm cơ bản), mất bao lâu với tỷ lệ tham gia mặc định, và danh mục mô phỏng
có vượt hạn mức không?

**Mô phỏng** — Lệnh chỉ chạy trong hệ thống; không gọi cổng đặt/hủy thật. So chi phí thực
với dải dự báo trước giao dịch.

## 4. Từ lệnh khớp (tick) đến nhận định

```
 0  Nguồn chính (thời gian thực)  +  nguồn phụ (T+1)
         |
 1  tầng lưu thô (bronze) — nguyên bản, có mã kiểm chứng
         |
 2  tầng chuẩn hóa (silver) — đơn vị chuẩn, cờ chất lượng
         |
 3  tính toán — mô-đun A / B / C trên đồng hồ sự kiện
         |
 4  mô phỏng khớp + đo chi phí (phát lại vòng hở)
         |
 5  API — kèm trạng thái chất lượng
         |
 6  bảng điều khiển (console) — theo dõi dòng ngoại, địa hình sổ, trước lệnh, báo cáo chi phí
```

**0 — Nguồn:** NEO là sự thật trong ngày; SSI chỉ nến ngày và tham chiếu —
không lấp chỗ trống một cách im lặng.

**1 — Tầng lưu thô:** Lưu bản ghi thô để **phát lại tái lập**; cùng bản ghi + cùng cấu hình → cùng
kết quả.

**2 — Tầng chuẩn hóa:** Chuẩn hóa đơn vị đồng/cổ, ngày phiên theo giờ Việt Nam; gắn cờ chất lượng.

**3 — Tính toán:** Không lấy giờ tường; mọi chỉ số tại thời điểm $t$ chỉ dùng dữ liệu
$\le t$; nền so sánh (baseline) chỉ từ phiên **trước**.

**4 — Mô phỏng:** Khớp trên luồng đã chấp nhận; từ chối thanh khoản ảo; báo chi phí,
độ trễ, phí.

**5 — API:** Mỗi phản hồi kèm trạng thái đủ / suy giảm / không dữ liệu / lỗi.

**6 — Bảng điều khiển:** Hiển thị giải thích cảnh báo — không tính lại công thức phía trình duyệt.

> **Đảm bảo:** đồng hồ sự kiện, không nhìn trước, không đặt lệnh thật — chỉ đọc thị
> trường và mô phỏng.

## 5. Mô-đun A — Theo dõi dòng ngoại

**Câu hỏi:** Có dấu hiệu nước ngoài **mua chậm, liên tục** thay vì một cục mạnh không?

**Trực giác:** Mỗi phút, lấy chênh mua–bán ròng nước ngoài từ khối tích lũy × giá trung bình
khớp phút — không dùng trường giá trị nhảy lung tung trên đường truyền. Chuỗi lệch dương
kéo dài làm bộ đếm $S^+$ vượt ngưỡng $h$ (ví dụ $h = 4$ là **ngưỡng**, không phải số phút).

**Cách hoạt động (tóm tắt):**

1. Tính chênh ròng và điểm z vững so với nền so sánh phiên trước.
2. Làm mượt và cập nhật bộ đếm $S^+$, $S^-$ (đặt lại đầu phiên).
3. Phân loại tích lũy/phân phối âm thầm hay mạnh; chỉ khi **một phía chiếm ưu thế**;
   tín hiệu hai chiều không mở cảnh báo hướng.

**CUSUM so với chuẩn riêng của mã:** $S^+$ / $S^-$ đo độ lệch so với nhịp dòng ngoại
*của chính mã đó* (nền so sánh phiên trước), không phải dấu của ΣΔNFV tuyệt đối trong
cửa sổ. Vì vậy nhãn «Tích lũy» vẫn có thể xuất hiện khi phiên vẫn bán ròng — nghĩa là
lực bán đang *nhẹ hơn* nhịp thường (CUSUM dương), chứ không phải khối ngoại đã chuyển
sang mua. Khi nhãn và dấu cửa sổ trái chiều, UI ghi rõ: «lực bán/mua giảm so với nhịp
thường (vẫn bán/mua ròng …)».

**Ví dụ thực** — số liệu lấy từ cơ sở dữ liệu phiên thử nghiệm (xem khối “Ví dụ từ dữ liệu”
trên trang; không dùng mã đang có tín hiệu hai chiều làm ví dụ tích lũy).

**Đọc trên màn hình Theo dõi dòng ngoại:** Hàng mã lên nhóm tích lũy âm thầm; biểu đồ chênh ròng dương liên tiếp;
so điểm z với đường chuẩn. Cảnh báo có thể leo từ âm thầm lên mạnh cùng hướng.

**Giới hạn:** Thiếu phiên sạch → làm nóng cùng phiên; khoảng trống luồng dữ liệu bỏ qua phút trong
bộ đếm; đột biến chỉ theo điểm z (không có chạy bộ đếm) là cảnh báo thông tin.

<details>
<summary>Chi tiết kỹ thuật</summary>

FORMULAS §A1–§A6: $\Delta NFV_b = \Delta FB_b - \Delta FS_b$.

$$
z_A = \frac{\Delta NFV - \mathrm{median}}{\mathrm{scale}}
$$

$$
\mathrm{scale} = \max(1.4826\cdot\mathrm{MAD},\mathrm{IQR}/1.349,s_{\mathrm{floor}})
$$

$s_{\mathrm{floor}} = {{analytics.foreign_flow.s_floor_vnd}}$ VND; spike
$|z_A| \ge {{analytics.foreign_flow.spike_z}}$.

CUSUM (§A4): $k = {{analytics.foreign_flow.cusum.k}}$, ngưỡng
$h = {{analytics.foreign_flow.cusum.h}}$, clip $|z| \le
{{analytics.foreign_flow.cusum.z_clip}}$.

Dominance (§A6): ACCUM cần $S^+ > h$ và $S^+ \ge S^-$; DIST cần $S^- > h$ và
$S^- > S^+$; cả hai vượt $h$ mà không âm thầm/mạnh → hỗn hợp (không cảnh báo hướng).

Âm thầm: $|R_{run}| \le c\cdot\sigma_{run}$, $c = {{analytics.foreign_flow.stealth_c}}$;
foreign share $\ge {{analytics.foreign_flow.fshare_min_pct}}$. Cooldown
{{analytics.foreign_flow.cooldown_min}} phút.

</details>

## 6. Mô-đun B — Toàn vẹn sổ

**Câu hỏi:** Mức giá đang nhìn có phải **tường thật** hay **ảnh** sắp bị kéo?

**Trực giác:** Hệ thống giữ **sổ ảo**: khớp trừ khối còn lại; phần biến mất không giải thích
bởi khớp = hủy. Tường là mức khối lớn bền vững; nếu khối tụt mạnh mà không đi cùng dời giá
sang mức tốt hơn → **rút lệnh**.

**Cách hoạt động (tóm tắt):**

1. Gán khớp vào mức đối diện trên sổ ảo (khớp thường sớm hơn sổ vài khung).
2. Mở theo dõi tường khi khối ≥ ngưỡng phần trăm cấu hình và đủ tuổi/khung.
3. Trong cửa sổ ngắn: ưu tiên nhận **dời giá**, phần còn lại là **rút**.
4. Đánh dấu tường tại giá tốt nhất; lọc sổ cũ kiểu nháy A→B→A.

**Ví dụ thực** — số liệu rút/dời giá lấy từ cơ sở dữ liệu (khối “Ví dụ từ dữ liệu”).

**Đọc trên bảng điều khiển:** Rút = rủi ro bẫy thanh khoản; dời giá = dịch chuyển tích cực.
Rút gần lúc tính trước lệnh → độ sâu sổ không đáng tin.

**Giới hạn:** Chỉ **ba mức** nhìn thấy; không thấy lệnh ẩn; đa mức rút đang thử nghiệm
(tắt mặc định) — không đưa vào bẫy.

<details>
<summary>Chi tiết kỹ thuật</summary>

FORMULAS §B5–§B11: wall persistence {{analytics.book.wall_min_snapshots}} snapshot,
`pull_removed_frac` = {{analytics.book.pull_removed_frac}},
`reprice_moved_frac` mặc định 0.50 (dời giá và rút lệnh loại trừ nhau).

STALE_BOOK §B8a: A→B→A trong $\le$ {{analytics.book.stale_book_max_sec}} s.

Trap `LIQUIDITY_TRAP`: $\ge$ {{analytics.book.trap_min_pulls}} pull và $z_{CR} \ge
{{analytics.book.trap_cancel_z}}$ trong {{analytics.book.trap_window_min}} phút.

Resilience $\tau$: phục hồi $\ge$ {{analytics.book.resilience_recovery_frac}} tiền-sweep;
censored {{analytics.book.resilience_censor_sec}} s.

</details>

## 7. Mô-đun C — Tác động trước lệnh & cổng hạn mức

**Câu hỏi:** Nếu đặt **một khoản lớn** ngay bây giờ, tác động bao nhiêu điểm cơ bản, lịch
khớp bao lâu, và cổng hạn mức có từ chối không?

**Trực giác:** Đi bộ ba mức sổ hiện tại cho chi phí nhìn thấy; mô hình căn bậc hai trên
giá trị khớp trung bình và biến động ngày cho dải dự báo; cổng so với hạn mức cấu hình.

**Cách hoạt động (tóm tắt):**

1. Chốt thời điểm sổ; đi bộ phía bán (mua) / phía mua (bán) tối đa ba mức.
2. Tính dải tác động theo công thức căn bậc hai.
3. Lập lịch phút với tỷ lệ tham gia mặc định.
4. Kiểm tra giá trị lệnh, tỷ lệ so với trung bình, tỷ trọng, tập trung danh mục, ngày thanh khoản.

**Ví dụ thực** — lệnh mô phỏng VIC 10 tỷ và chi phí thực lấy từ cơ sở dữ liệu
(khối “Ví dụ từ dữ liệu”).

**Đọc trên bảng điều khiển:** Dải trước lệnh và cờ hạn mức; sau mô phỏng, bảng chi phí: điểm
thực hiện, độ trễ, phí; so với dải dự báo.

**Cơ chế mô phỏng (4 bước):**

1. Tính trước lệnh (tác động + cổng hạn mức) tại thời điểm chọn.
2. Đặt lệnh mô phỏng — không gửi ra thị trường.
3. Khớp theo tỷ lệ tham gia trên sổ ảo khi phát lại hoặc chạy trực tiếp.
4. Đo chi phí so với dải dự báo.

**Giới hạn:** Chỉ độ sâu **nhìn thấy**; rút gần thời điểm tính → sổ không tin cậy;
chuẩn ngày từ nguồn phụ có độ trễ một ngày.

<details>
<summary>Chi tiết kỹ thuật</summary>

FORMULAS §C2–§C6:

$$
I_{\mathrm{bps}}(Q;\kappa) = 0.5\cdot\mathrm{spread\_bps} + \kappa \cdot \sigma_d
\cdot \sqrt{Q/\mathrm{ADV20}} \cdot 10^4
$$

Bảng ngưỡng (không nằm trong công thức toán):

| Kiểm tra | Ngưỡng |
|----------|--------|
| Notional đơn | {{limits.order_notional_max_vnd}} VND |
| Participation vs ADV20 | {{limits.participation_adv}} |
| Trọng số sau lệnh | {{limits.post_trade_weight}} |
| HHI | {{limits.post_trade_hhi}} |
| Top-3 | {{limits.post_trade_top3}} |
| Liquidity days | {{limits.liquidity_days}} |

Sim: `rho_portfolio` = {{limits.rho_portfolio}}; mô phỏng vòng hở — chi phí thực thường
thấp hơn dự báo tác động lâu dài.

</details>

## 8. Tin cậy

> **Tái lập:** cùng bản ghi thô + cùng cấu hình → cùng mã băm kết quả — giá trị khóa trong
> bộ khóa dự án.

- **Chất lượng trong ngày:** sổ chéo/khóa, lệch bước giá, đặt lại cộng dồn, trùng khung, khoảng trống luồng dữ liệu.
- **Trạng thái API:**
  - **Đủ** — luồng dữ liệu đủ cho chỉ số yêu cầu.
  - **Suy giảm** — vẫn hiển thị nhưng có cờ (làm nóng, sổ mỏng, phiên thiếu, …).
  - **Không dữ liệu** — không có bản ghi cho thời điểm chọn.
  - **Lỗi** — đường ống chặn tin cậy số (không suy diễn im lặng).

Bảng điều khiển luôn hiện mã chạy và trạng thái chất lượng — không ẩn khi xấu.

## 9. Giới hạn trung thực

1. **Sổ ba mức** — ảnh chụp, không từng lệnh; không thấy lệnh ẩn hay khối ngoài cửa sổ.
2. **Lịch sử trong ngày** của dữ liệu thử nghiệm từ **16/11/2026**; nền so sánh dài hạn phụ thuộc nến ngày nguồn phụ.
3. **Sổ cũ / nhiễu** — bộ lọc giảm cảnh báo giả nhưng không triệt hết.
4. **Rút đa mức** — thử nghiệm, **tắt** mặc định; không nuôi bẫy.
5. **Mô phỏng vòng hở** — chi phí thực thường thấp hơn dự báo.
6. **Nguồn phụ** — trung bình khớp, biến động ngày, ròng ngày hoàn tất; không thay nguồn chính thời gian thực.

> Chúng tôi ghi rõ những giới hạn này trên giao diện và trong khóa — không bán “tín hiệu chắc
> chắn”.

## 10. Thuật ngữ & miễn trừ

| Thuật ngữ | Ý nghĩa ngắn |
|-----------|----------------|
| **Rút lệnh** | Khối tường biến mất không giải thích bởi khớp hay dời giá |
| **Dời giá** | Khối xuất hiện ở mức tốt hơn cùng phía |
| **Tường** | Mức khối lớn bền (ngưỡng phần trăm cấu hình) đủ tuổi |
| **Tại giá tốt** | Tường ở mức tốt nhất lúc bắt đầu theo dõi |
| **Chi phí thực** | Độ lệch so với giá quyết định (điểm cơ bản) |
| **Tỷ lệ tham gia** | Phần khối lượng kỳ vọng dùng để khớp |
| **Trung bình khớp** | Trung bình giá trị khớp nhiều phiên (nguồn phụ) |
| **Biến động ngày** | Độ lệch lợi suất log ngày (nguồn phụ) |
| **Tầng lưu thô / chuẩn hóa** | Bản ghi gốc / bản ghi đã chuẩn hóa đơn vị, trước bước tính toán |

**Công cụ phân tích học thuật, không phải khuyến nghị đầu tư.** Kết quả phụ thuộc luồng dữ liệu,
giả định mô hình và ngưỡng tại thời điểm chạy. Không có lệnh thật trên thị trường.
