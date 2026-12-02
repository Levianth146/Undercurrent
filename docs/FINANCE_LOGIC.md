# Logic tài chính của Undercurrent

🇻🇳 Tiếng Việt · [🇬🇧 English](FINANCE_LOGIC.en.md)

Tài liệu này giải thích **vì sao** các con số của Undercurrent có ý nghĩa, bằng lời thường và ví dụ tính tay. Bạn không cần biết trước thống kê hay vi cấu trúc thị trường.

- Muốn công thức chính xác đến từng điều kiện biên: [`FORMULAS.md`](FORMULAS.md) (tiếng Anh, là nguồn sự thật; mã nguồn khớp với tệp đó).
- Muốn biết cách bấm trên giao diện: [`USER_GUIDE.md`](USER_GUIDE.md).
- Muốn biết điều gì chưa làm được: [`LIMITATIONS.md`](LIMITATIONS.md).

> **Công cụ phân tích học thuật, không phải khuyến nghị đầu tư.** Mọi con số dưới đây là *dấu hiệu*; không có con số nào là dự báo giá hay bằng chứng thao túng.

**Quy ước ví dụ.** Ví dụ mang nhãn *(giả định)* dùng số tự đặt để minh hoạ cách tính. Ví dụ mang nhãn *(dữ liệu thật)* lấy từ bộ kiểm thử của dự án (VIC, phiên 2026-11-16).

---

## Mục lục

1. [Bức tranh chung](#1-bức-tranh-chung)
2. [Luật thị trường Việt Nam](#2-luật-thị-trường-việt-nam)
3. [Từ bản tin thô đến bar](#3-từ-bản-tin-thô-đến-bar)
4. [Bộ công cụ thống kê](#4-bộ-công-cụ-thống-kê)
5. [Module A: dòng tiền ngoại](#5-module-a-dòng-tiền-ngoại)
6. [Module B: toàn vẹn sổ lệnh](#6-module-b-toàn-vẹn-sổ-lệnh)
7. [Module C: tác động và cổng hạn mức](#7-module-c-tác-động-và-cổng-hạn-mức)
8. [Mô phỏng khớp lệnh và TCA](#8-mô-phỏng-khớp-lệnh-và-tca)
9. [Rủi ro danh mục](#9-rủi-ro-danh-mục)
10. [Basis hợp đồng tương lai](#10-basis-hợp-đồng-tương-lai)
11. [Đối soát NEO với SSI](#11-đối-soát-neo-với-ssi)
12. [Nguồn gốc các ngưỡng](#12-nguồn-gốc-các-ngưỡng)
13. [Cách đọc một tín hiệu cho đúng](#13-cách-đọc-một-tín-hiệu-cho-đúng)
14. [Bảng thuật ngữ](#14-bảng-thuật-ngữ)
15. [Tài liệu tham khảo](#15-tài-liệu-tham-khảo)

---

## 1. Bức tranh chung

Ba câu hỏi, mỗi câu dựa trên một lớp dữ liệu khác nhau:

```text
  Dữ liệu                         Câu hỏi                         Kết quả
  ─────────────────────────────   ───────────────────────────    ─────────────────────────
  Khối lượng ngoại mua/bán        A. Ngoại có gom âm thầm?        Phân loại + cảnh báo
  (cộng dồn theo thời gian)                                       (STEALTH, AGGRESSIVE, …)

  Sổ lệnh 3 mức + khớp lệnh       B. Sổ lệnh có bẫy ảo?           PULL, SWEEP, LIQUIDITY_TRAP
  (ảnh chụp liên tiếp)

  Sổ lệnh + lịch sử ngày          C. Lệnh lớn tốn bao nhiêu?      Khoảng chi phí, thời gian,
  + danh mục + hạn mức                                            PASS/WARN/REJECT
```

Ba nguyên tắc chung cho mọi công thức:

1. **Không nhìn trước.** Giá trị tại thời điểm *t* chỉ dùng dữ liệu có thời gian ≤ *t*. Baseline chỉ dùng các phiên *trước*.
2. **Thiếu thì nói thiếu.** Nếu mẫu số bằng 0 hoặc đầu vào thiếu, kết quả là "không có" kèm cờ lý do, không phải 0.
3. **Chỉ tính khi sổ lệnh có nghĩa.** Bỏ ATO, ATC, thoả thuận và nghỉ trưa (xem mục 2).

---

## 2. Luật thị trường Việt Nam

Cấu hình trong `configs/market_rules.yaml`, không viết cứng trong mã. Nếu NEO cung cấp trường nào (giá trần/sàn, trạng thái phiên) thì ưu tiên trường đó; giá trị tính ra chỉ để đối chiếu.

| Nội dung | HOSE | HNX | UPCoM |
|---|---|---|---|
| Bước giá | < 10.000đ: 10đ · 10.000 đến dưới 50.000đ: 50đ · ≥ 50.000đ: 100đ | 100đ | 100đ |
| Lô giao dịch | 100 cổ phiếu | 100 | 100 |
| Biên độ giá so với giá tham chiếu | ±7% | ±10% | ±15% |

**Giá trần và sàn:** `trần = làm tròn xuống theo bước giá của (tham chiếu × (1 + biên độ))`, `sàn = làm tròn lên theo bước giá của (tham chiếu × (1 − biên độ))`.

**Các pha trong ngày (HOSE):**

```text
09:00        09:15                    11:30      13:00            14:30   14:45   15:00
 │── ATO ──│────── Khớp liên tục ────│─ nghỉ ──│─ Khớp liên tục ─│─ ATC ─│─ TT ─│
```

- **ATO / ATC:** phiên khớp lệnh định kỳ mở/đóng cửa. Sổ lệnh lúc này chỉ là giá chỉ báo.
- **Thoả thuận (TT):** giao dịch thoả thuận, không đi qua sổ lệnh liên tục.
- Hợp đồng tương lai VN30F: ATO 08:45–09:00, khớp liên tục 09:00–11:30 và 13:00–14:30, ATC 14:30–14:45; bước giá 0,1 điểm.

> **Vì sao loại bỏ các pha này?** Trong ATO/ATC, "độ sâu" và "spread" không phản ánh thanh khoản có thể khớp ngay. Đưa chúng vào sẽ làm sai mọi thống kê sổ lệnh. Nghỉ trưa cũng không phải "mất dữ liệu".

**Thanh toán T+2:** cổ phiếu mua hôm nay chỉ bán được từ chiều ngày T+2. Pre-trade chỉ cho bán số đã *thanh toán xong*.

**Thuế và phí:** thuế bán 0,1% trên giá trị bán; phí môi giới cấu hình trong `configs/fees.yaml` (hiện là giá trị minh hoạ 0,15%, cần thay bằng biểu phí công bố trước khi dùng thật).

**Room ngoại:** hạn mức sở hữu nước ngoài còn lại. Khi room gần cạn, ngoại bị chặn mua; tín hiệu gom khi đó kém ý nghĩa (cờ `ROOM_TIGHT` khi dùng ≥ 95%).

---

## 3. Từ bản tin thô đến bar

### 3.1 Vấn đề của dữ liệu stream

NEO phát bản tin *khi có thay đổi*, không đều đặn. Một mã kém thanh khoản có thể im lặng 20 đến 40 giây dù luồng vẫn khoẻ. Nên mọi thống kê trượt đều chạy trên **bar** (khung thời gian cố định), không chạy trên bản tin thô.

### 3.2 Bar

- Lưới cố định **15 giây** và **1 phút**, căn theo đồng hồ địa phương, chỉ trong pha khớp liên tục. Bar `b` phủ khoảng `(đầu_b, cuối_b]`.
- Mỗi bar có: giá khớp cuối (`last`), giá giữa sổ lệnh cuối (`mid`), khối lượng và giá trị (`vol`, `val`), dòng ngoại mua/bán, và các thống kê sổ lệnh **trung bình theo thời gian** (spread theo tick, độ sâu mua/bán theo VND, OBI).
- Bar không có giao dịch: giữ giá cũ, gắn cờ `no_trade`. Với dòng ngoại, "không giao dịch" là **quan sát thật** có giá trị 0 (nó vào baseline).

### 3.3 Bộ đếm cộng dồn và vì sao phải "làm đơn điệu"

NEO báo các số *cộng dồn* trong ngày (tổng khối lượng, khối lượng ngoại mua, …). Muốn biết "trong phút này đã khớp bao nhiêu", phải lấy hiệu của hai lần đọc. Nhưng đôi khi một bản sao cũ của dữ liệu chen vào, làm số tụt xuống rồi lại hồi. Nếu lấy hiệu thô, ta được dòng tiền **âm giả** rồi **dương giả**.

Giải pháp: dùng chuỗi `C(t) = giá trị lớn nhất đã thấy đến t`. Một giá trị thấp hơn `C` bị coi là bản sao cũ: không tạo dòng tiền, và lúc nó hồi lại cũng không bị đếm lại. Chỉ khi bộ đếm thấp hơn `C` **đủ lâu** (≥ 20 khung liên tiếp **và** ≥ 60 giây) mới coi là reset thật.

*Ví dụ (giả định):* các lần đọc khối lượng ngoại mua: 1.000 → 1.200 → **900** (bản sao cũ) → 1.300. Hiệu thô: +200, **−300**, **+400** (cộng lại +300). Chuỗi đơn điệu: 1.000 → 1.200 → 1.200 → 1.300, tức +200, 0, +100 (cộng lại +300). Tổng bằng nhau, nhưng không có dòng âm giả ở giữa.

### 3.4 Giá trị ngoại: vì sao tự tính

Trường *giá trị* ngoại mua/bán của NEO dao động, không đơn điệu. Hệ thống không dùng nó mà tính:

```text
ΔNFV (VND) = (Δ KL ngoại mua − Δ KL ngoại bán) × VWAP của bar
VWAP của bar = Δ tổng giá trị khớp / Δ tổng khối lượng khớp
```

---

## 4. Bộ công cụ thống kê

Ba công cụ được dùng lặp đi lặp lại.

### 4.1 Robust z-score: "lệch bao nhiêu so với bình thường?"

z-score thường dùng trung bình và độ lệch chuẩn. Nhưng chỉ cần một vài phút đột biến, hai số đó đã bị kéo lệch và thước đo hỏng. **Robust z** dùng *trung vị* và *MAD* (độ lệch tuyệt đối trung vị), vốn không bị ngoại lai kéo:

```text
rz(x) = (x − trung_vị(S)) / thang_đo
thang_đo = max( 1,4826 × MAD(S),  IQR(S)/1,349,  sàn )
```

- `1,4826` và `1,349` làm cho thang đo tương đương độ lệch chuẩn khi dữ liệu có phân phối chuẩn.
- **Sàn thang đo** (module A: 50 triệu VND): ở phút yên ắng, MAD gần 0 khiến z phóng đại vô hạn. Sàn chặn việc đó.
- Nếu MAD và IQR cùng bằng 0: kết quả "không có" + cờ `DEGENERATE_BASELINE`. Không bao giờ chia cho ε.
- Cần tối thiểu **30 điểm** baseline, ít hơn thì "không có" + `INSUFFICIENT_BASELINE`.

*Ví dụ (giả định):* baseline có trung vị 10 triệu, MAD 20 triệu, IQR/1,349 ≈ 22 triệu. `1,4826 × 20 = 29,7 triệu` và `22 triệu` đều nhỏ hơn sàn 50 triệu nên thang đo là **50 triệu**. Phút đang xét có ΔNFV = 150 triệu: `z = (150 − 10) / 50 = 2,8`. Chưa vượt ngưỡng đột biến 3,5, đúng như trực giác: 150 triệu trong phút yên ắng chưa phải chuyện lớn.

### 4.2 CUSUM: "lệch có bền không?"

Một phút đột biến không đủ kết luận. **CUSUM** cộng dồn những độ lệch cùng chiều, trừ đi một "khoản miễn" `k` mỗi bước để nhiễu không tích luỹ; chỉ báo khi tổng vượt ngưỡng `h`:

```text
z̃ = cắt(z, ±5)                    ← cắt z để một phút cực đoan không áp đảo
S⁺ mới = max(0, S⁺ cũ + z̃ − k)    ← tích luỹ phía mua
S⁻ mới = max(0, S⁻ cũ − z̃ − k)    ← tích luỹ phía bán
k = 0,5 ;  h = 4,0
```

CUSUM đặt lại về 0 ở đầu phiên và giữ nguyên qua giờ nghỉ trưa. Hai phía chạy **độc lập**: một nhịp ngược chiều ngắn không xoá mất chuỗi đang chạy.

*Ví dụ (giả định):* z̃ lần lượt 1,2; 2,5; 3,1; 2,8; 1,9.

| Bar | z̃ | S⁺ = max(0, S⁺ trước + z̃ − 0,5) | Vượt h = 4? |
|---|---|---|---|
| 1 | 1,2 | 0,7 | không |
| 2 | 2,5 | 2,7 | không |
| 3 | 3,1 | 5,3 | **có** |
| 4 | 2,8 | 7,6 | có |
| 5 | 1,9 | 9,0 | có |

Một z̃ đơn lẻ lớn nhất chỉ là 3,1 (chưa tới 3,5 của một đột biến), nhưng CUSUM bắt được độ **bền** của dòng mua. Với quy tắc "giữ ≥ 3 bar liên tiếp" (mục 5.5), cảnh báo phát ra ở bar 5.

### 4.3 Baseline theo khung giờ: "so với đúng thời điểm đó"

Khối lượng trong ngày có hình chữ U: sôi động lúc mở và đóng, trầm ở giữa. Một dòng ngoại 200 triệu lúc 9:20 là bình thường, nhưng lúc 10:45 thì lớn. Vì vậy, bar thứ `s` của hôm nay được so với các bar ở vị trí `s ± 2` của **10 phiên trước** (tối thiểu 5 phiên).

Khi chưa đủ 5 phiên trước, dùng baseline "gộp mọi khung giờ" và gắn cờ khởi động (`WARMUP_BASELINE`).

> **Hiện trạng module A:** engine chưa truyền mẫu của các phiên trước vào module A, nên baseline luôn là cửa sổ mở rộng *trong cùng phiên* và mọi cảnh báo A mang cờ `WARMUP_SAME_SESSION` (mức nghiêm trọng bị chặn ở INFO). Đây là việc tiếp theo; xem [`LIMITATIONS.md`](LIMITATIONS.md).

### 4.4 Phân vị thực nghiệm

`pct(x) = (số điểm baseline < x + 0,5 × số điểm = x) / tổng số điểm`. Cho biết x nằm ở "phần trăm thứ mấy" của lịch sử.

---

## 5. Module A: dòng tiền ngoại

**Câu hỏi:** khối ngoại có đang gom (hoặc xả) một cách âm thầm không?

### 5.1 Các bước

| Bước | Tính gì | Công thức (rút gọn) |
|---|---|---|
| 1 | Dòng ròng ngoại mỗi bar | `ΔNFV = (ΔKL mua − ΔKL bán) × VWAP` |
| 2 | Tỷ trọng ngoại trong thanh khoản | `FShare = (ΔFB + ΔFS) / giá trị khớp của bar` |
| 3 | Mức bất thường | `zA = robust z của ΔNFV so với baseline cùng khung giờ` |
| 4 | Độ bền | CUSUM `S⁺`, `S⁻` trên `zA` đã cắt ±5 |
| 5 | Giá phản ứng chưa | `R_run = ln(mid hiện tại / mid trước khi chuỗi bắt đầu)`, so với `σ_run = σ_1m × √số bar` |
| 6 | Bối cảnh | room đã dùng `RU = 1 − room còn / room tổng`; dòng ngoại trên hợp đồng tương lai (chỉ giải thích, không kích hoạt) |

### 5.2 Phân loại

Phía nào **áp đảo** thì mới có nhãn có hướng:

- `S⁺ > h` và `S⁺ ≥ S⁻` → xét **gom** (ACCUM).
- `S⁻ > h` và `S⁻ > S⁺` → xét **xả** (DIST).
- Còn lại → **MIXED** ("tín hiệu hai chiều"), không phát cảnh báo có hướng.

Với phía gom, nhìn giá (xả thì lật dấu `R_run`; `c = 1,0`):

| Điều kiện | Nhãn | Ý nghĩa |
|---|---|---|
| `\|R_run\| ≤ c·σ_run` **và** `pct(FShare) ≥ 0,6` | **STEALTH_ACCUMULATION** | Ngoại gom đều, tỷ trọng ngoại cao, mà giá gần như đứng yên → **gom âm thầm** |
| `R_run > c·σ_run` | **AGGRESSIVE_ACCUMULATION** | Giá đã chạy theo dòng tiền → gom quyết liệt, không còn "âm thầm" |
| còn lại | **ACCUMULATION** | Gom nhưng chưa đủ điều kiện hai loại trên (ví dụ tỷ trọng ngoại thấp) |
| `R_run < −c·σ_run` | thêm cờ **ABSORPTION** | Ngoại gom nhưng giá đi ngược: có bên khác đang bán mạnh hơn |

Phía xả đối xứng (STEALTH_DISTRIBUTION, AGGRESSIVE_DISTRIBUTION, …).

Ngoài ra có **FLOW_SPIKE** (thông tin): `|zA| ≥ 3,5` mà chưa có nhãn có hướng.

*Ví dụ (giả định):* chuỗi CUSUM đã chạy 10 bar, `σ_1m = 5 bps`, nên `σ_run = 5 × √10 ≈ 15,8 bps`. Giá giữa sổ lệnh tăng 6 bps trong 10 phút: `6 ≤ 15,8` (giá chưa phản ứng đáng kể). Nếu phân vị `FShare` ≥ 0,6 thì nhãn là **STEALTH_ACCUMULATION**. Nếu giá đã tăng 25 bps thì là **AGGRESSIVE_ACCUMULATION**.

### 5.3 Ước lượng σ (độ biến động giá mỗi phút)

`σ_1m` lấy từ độ lệch tuyệt đối trung vị (nhân 1,4826) của lợi suất log mid 1 phút trong baseline. Khi chưa đủ dữ liệu phiên trước, dùng `σ_1m = σ_ngày / √225` từ lịch sử SSI (60 phiên, giá điều chỉnh), gắn cờ `SIGMA_FROM_DAILY`. Không có cả lịch sử ngày thì cờ `NO_SIGMA` và **không phân loại** (không bao giờ đặt σ = 0).

### 5.4 Cấp độ nghiêm trọng

- Engine: INFO (đột biến, hoặc mọi cảnh báo trong giai đoạn khởi động), WARN (có phân loại), HIGH (có phân loại **và** `|zA_ngày| ≥ 2` cùng hướng).
- Hiển thị trên giao diện theo **bội số của ngưỡng**: `m = |tín hiệu| / ngưỡng` với ngưỡng là `h` cho phân loại; `m ≥ 1` → thông tin, `m ≥ 3` → cảnh báo, `m ≥ 10` → báo động. (Không đổi mức nghiêm trọng lưu trong CSDL.)

### 5.5 Giữ ổn định cảnh báo

- **Hysteresis:** một hướng phải giữ ≥ 3 bar 1 phút liên tiếp mới phát cảnh báo; đổi hướng cũng phải giữ ≥ 3 bar trước khi cảnh báo cũ kết thúc.
- **Cooldown 10 phút** theo hướng; vào lại trong thời gian đó thì mở lại đúng cảnh báo cũ.
- Đổi loại con cùng hướng (ví dụ từ STEALTH sang generic) không mở cảnh báo mới; leo thang lên AGGRESSIVE được phép và gắn `parent_alert_id`.

### 5.6 Số liệu cả ngày

- Phiên đã kết thúc: `NFV_ngày = giá trị ngoại mua − giá trị ngoại bán` từ lịch sử SSI.
- Phiên đang chạy: tổng `ΔNFV` các bar cộng phần "hạt giống" ban đầu, gắn `PROVISIONAL` cho tới khi SSI chốt.
- `zA_ngày` so với 60 phiên đã kết thúc.

### 5.7 Xếp hạng

Mỗi phút, các mã được xếp theo: STEALTH trước, rồi AGGRESSIVE, rồi chung, rồi MIXED/không có; trong cùng bậc theo CUSUM giảm dần, rồi `|zA|`, rồi tên mã. Mã đang khởi động xếp sau các mã cùng bậc.

---

## 6. Module B: toàn vẹn sổ lệnh

**Câu hỏi:** độ dày của sổ lệnh có phải thanh khoản thật?

### 6.1 Thước đo cơ bản (mỗi ảnh chụp)

| Thước đo | Công thức | Đọc thế nào |
|---|---|---|
| Spread theo tick | `(ask1 − bid1) / bước giá` | Phải là số nguyên ≥ 1 khi khớp liên tục |
| Spread bps | `(ask1 − bid1) / mid × 10⁴` | Chi phí "vượt chênh lệch mua-bán" |
| Độ sâu | `Σ qty` và `Σ giá × qty` trên 3 mức | Có bao nhiêu để khớp |
| OBI | `(Dbid − Dask) / (Dbid + Dask)` ∈ [−1, 1] | > 0: bên mua dày hơn |
| WOBI | OBI có trọng số `1/k` theo mức | Nhấn mạnh mức gần giá |
| OFI | Cont–Kukanov–Stoikov, trên 3 mức | Áp lực dòng lệnh ròng |

### 6.2 Khớp hay huỷ? Sổ lệnh ảo

Khi độ sâu ở một mức giảm đi, có hai khả năng: **bị khớp** (thật) hoặc **bị huỷ** (có thể ảo). Muốn phân biệt, cần biết bao nhiêu đã khớp ở mức đó.

Khó khăn: NEO gửi thông tin khớp (khối lượng cộng dồn, giá cuối) và thông tin sổ lệnh trong **các bản tin khác nhau**; lệnh khớp thường đến sớm hơn 1 đến 3 bản tin so với lúc sổ lệnh phản ánh nó. Nếu cứ thấy sổ lệnh giảm mà chưa thấy khớp thì sẽ nhầm thành "huỷ".

Giải pháp, một **sổ lệnh ảo** theo từng mã: bắt đầu từ sổ lệnh quan sát gần nhất, mỗi lần có khối lượng khớp mới thì "đi" từ giá tốt nhất ra phía ngoài, trừ dần khối lượng vào từng mức. Khi sổ lệnh thật cập nhật, phần giảm còn lại **sau khi trừ phần đã khớp** mới là huỷ:

```text
Rem(p)     = max(0, q_trước(p) − q_sau(p))        ← giảm bao nhiêu ở mức p
Cancel(p)  = max(0, Rem(p) − Khớp(p))             ← phần còn lại sau khi trừ khớp
```

Khoảng nào không giải thích nổi (VWAP ngầm định lệch hơn 1 tick so với VWAP thật) thì gắn `AMBIGUOUS_EXEC` và **không ghi huỷ** cho khoảng đó.

### 6.3 Bức tường biến mất: REPRICE hay PULL?

**Bức tường (wall):** mức giá có khối lượng ≥ phân vị 90 của các mức giá của mã đó, tồn tại đủ lâu (≥ 1 giây; ≥ 3 giây nếu ở giá tốt nhất), và không phải mức trần/sàn.

Khi tường giảm mạnh, tách ba khả năng:

| Điều gì xảy ra | Nhãn | Ý nghĩa |
|---|---|---|
| ≥ 50% lượng bị rút *dời sang* một giá tích cực hơn cùng phía, và vẫn ở đó ở bản tin sau | **REPRICE** | Cùng người chỉ đổi giá, không phải thanh khoản biến mất |
| ≥ 80% lượng bị huỷ, giá tiến lại gần (hoặc tường đang ở giá tốt nhất), và không hồi phục sau 1 giây | **PULL** | Thanh khoản "ảo" bị rút khi cần |
| Lượng quay lại ngay (sổ lệnh nhấp nháy) | bị loại | Nhiễu của bản sao dữ liệu |

Hai lớp lọc nhiễu quan trọng: **chống tiếng vang của lệnh khớp** (nếu lượng khớp tại mức đó trước thời điểm xét đã ≥ 50% lượng tường thì không phát sự kiện) và **xác nhận ở bản tin sau**.

*Ví dụ (dữ liệu thật, VIC 2026-11-16 13:04):* tường ở giá bán 248.300 có 6.900 cổ phiếu (≈ 1,713 tỷ VND). Khoảng 34,5 giây sau, tường biến mất; trừ phần khớp, huỷ ròng là 6.700 cổ phiếu (97% tường, ≥ ngưỡng 80%) tương đương ≈ 1,664 tỷ VND. Đây là một **PULL** trên phía bán.

### 6.4 SWEEP và độ hồi phục

**Sweep:** một lệnh ăn hết hàng đợi tốt nhất và giá tốt nhất dịch đi. Hệ thống đo `τ`: bao lâu sau đó spread và hàng đợi tốt nhất hồi về ≥ 80% mức trước đó. `τ` bị cắt tại 120 giây (hoặc hết pha khớp). `τ` lớn nghĩa là sổ lệnh khó hồi phục.

### 6.5 Cờ tổng hợp

- **THIN_BOOK:** tổng độ sâu (VND) nằm ở phân vị ≤ 10% của chính nó **và** spread ≥ 2 tick.
- **LIQUIDITY_TRAP ("dấu hiệu thanh khoản ảo")**, chỉ cổ phiếu, xét mỗi phút ở một phía: trong 5 phút gần nhất có **≥ 2 PULL** cùng phía **và** tỷ lệ huỷ bất thường (`zCR ≥ 3`). Mức WARN; lên HIGH nếu phía đối diện cũng mỏng hoặc hồi phục chậm bất thường.

`Tỷ lệ huỷ CR = Σ huỷ / Σ độ sâu` trong bar; `zCR` là robust z của nó theo baseline cùng khung giờ.

> Đây là **dấu hiệu mô tả**, không phải bằng chứng thao túng. Dữ liệu chỉ có 3 mức, không thấy lệnh đơn lẻ.

---

## 7. Module C: tác động và cổng hạn mức

**Câu hỏi:** mua hoặc bán X đồng ngay bây giờ sẽ tốn bao nhiêu, mất bao lâu, và có vi phạm hạn mức nào không?

### 7.1 Đầu vào và dữ liệu tham chiếu

Mã, chiều (mua +1 / bán −1), giá trị `N` hoặc số lượng, `as_of` (mặc định: dữ liệu mới nhất), tỷ lệ tham gia tối đa `ρ` (mặc định 10%), giá giới hạn (tuỳ chọn).

Sổ lệnh dùng là **ảnh chụp "đã chấp nhận" mới nhất có thời gian ≤ as_of**. Thanh khoản trung bình `ADV20_vnd` là trung bình giá trị khớp 20 phiên gần nhất (tính theo *giá trị* để không bị méo khi có sự kiện doanh nghiệp đổi số cổ phiếu); `σ_ngày` là độ lệch chuẩn robust của lợi suất log ngày (giá điều chỉnh, 60 phiên).

### 7.2 Bước 1. Số lượng

`Q = làm tròn xuống theo lô 100 của (N / giá_tham_chiếu)`, với giá tham chiếu là giá bán tốt nhất khi mua, giá mua tốt nhất khi bán.

### 7.3 Bước 2. Đi qua sổ lệnh hiển thị

Lấp lần lượt từng mức trong 3 mức (dừng ở giá giới hạn hoặc giá trần): `Q_vis = Σ x_k`, `VWAP_vis = Σ x_k·p_k / Q_vis`.

*Ví dụ (dữ liệu thật, VIC 2026-11-16 13:04:03.386, mua 10 tỷ):*

| Mức | Giá bán | Khối lượng |
|---|---|---|
| 1 | 248.100 | 200 |
| 2 | 248.200 | 400 |
| 3 | 248.300 | 6.900 |

- `Q = floor(10.000.000.000 / (248.100 × 100)) × 100 = 40.300` cổ phiếu.
- Đi qua 3 mức: `Q_vis = 200 + 400 + 6.900 = 7.500` cổ phiếu, chỉ **18,6%** của Q.
- `VWAP_vis = (200×248.100 + 400×248.200 + 6.900×248.300) / 7.500 = 248.289,33`.
- Hơn 80% lệnh **không thể khớp ngay** trong sổ lệnh đang hiển thị. Và chính 6.900 cổ phiếu ở mức 3 sẽ bị rút ~34,5 giây sau (ví dụ PULL ở mục 6.3); pre-trade lúc 13:04:38 gắn `VISIBLE_DEPTH_UNRELIABLE`.

### 7.4 Bước 3. Chi phí tác động: luật căn bậc hai

```text
I_bps(Q; κ) = 0,5 × spread_bps  +  κ × σ_ngày × √(Q / ADV20) × 10⁴
```

- **0,5 × spread:** chi phí vượt qua chênh lệch mua-bán (trả nửa spread).
- **Số hạng căn bậc hai:** tác động giá. Lệnh gấp 4 lần không tốn gấp 4 lần mà chỉ gấp 2 lần *phần tác động* (vì căn bậc hai). Thực nghiệm trên nhiều thị trường ủng hộ dạng này (Almgren và cộng sự 2005; Tóth và cộng sự 2011).
- **κ ∈ {0,5; 1,0}:** hệ số từ khoảng được báo cáo trong văn liệu, *chưa hiệu chỉnh* trên dữ liệu thực hiện của hệ thống, nên kết quả luôn là **khoảng** `[I_lo, I_hi]`.
- Chi phí VND = `I_bps / 10⁴ × Q × mid`.
- `I_bps` **không phụ thuộc ρ**: tỷ lệ tham gia chỉ ảnh hưởng *lịch thực thi* (bước 5).

*Ví dụ (giả định):* Q = 40.300, giá ~248.000đ, spread 4 bps, `σ_ngày = 2%`, `ADV20 = 400.000` cổ phiếu. `Q/ADV20 = 0,10075`, `√ = 0,3174`.

| κ | Tính | Tác động | Chi phí |
|---|---|---|---|
| 0,5 | `2 + 0,5 × 0,02 × 0,3174 × 10⁴` | **33,7 bps** | ≈ 33,7 triệu VND |
| 1,0 | `2 + 1,0 × 0,02 × 0,3174 × 10⁴` | **65,5 bps** | ≈ 65,4 triệu VND |

(Bộ kiểm thử của dự án ghi khoảng dự báo thật cho ví dụ VIC 10 tỷ là `[16,18; 30,34]` bps, với dữ liệu thật của mã đó.)

### 7.5 Bước 4. Kiểm tra trần/sàn

Giá trung bình kỳ vọng `P̂ = mid × (1 + chiều × I_hi/10⁴)`. Nếu mua mà `P̂` vượt giá trần (hoặc bán mà thấp hơn sàn) thì gắn cờ `BAND_BREACH_LIKELY` và báo phần có thể khớp trong biên độ.

### 7.6 Bước 5. Lịch thực thi

Với khối lượng kỳ vọng mỗi phút `EV(slot)` (trung vị các bar cùng khung giờ của ≥ 5 phiên trước; nếu chưa đủ thì `ADV20/225`, cờ `FLAT_PROFILE`):

```text
Năng lực sau m phút = Σ ρ × EV(slot đầu + j),  j = 0 … m−1
Số phút cần = m nhỏ nhất sao cho năng lực ≥ Q
```

Nếu hết phiên vẫn chưa đủ: ước lượng số ngày `≈ Q / (ρ × ADV20)` và cờ `MULTI_DAY`.

*Ví dụ (giả định, tiếp):* `EV = 400.000/225 ≈ 1.778` cổ phiếu/phút, `ρ = 10%` → 178 cổ phiếu/phút. `40.300 / 177,8 ≈ 227` phút ≈ 3,8 giờ.

### 7.7 Bước 6. Cổng hạn mức

Mười hai kiểm tra; mỗi kiểm tra trả PASS / WARN / REJECT cùng **giá trị đo**, **ngưỡng**, **lý do**. Kết quả chung = kiểm tra tệ nhất.

| Kiểm tra | Đo gì | WARN | REJECT |
|---|---|---|---|
| `ORDER_NOTIONAL_MAX` | Giá trị lệnh | ≥ 5 tỷ | ≥ 20 tỷ |
| `PARTICIPATION_ADV` | `Q × giá / ADV20_vnd` | ≥ 5% | ≥ 10% |
| `POST_TRADE_WEIGHT` | Tỷ trọng một mã sau lệnh | ≥ 20% | ≥ 30% |
| `POST_TRADE_HHI` | Chỉ số tập trung HHI | ≥ 0,25 | ≥ 0,35 |
| `POST_TRADE_TOP3` | Tổng 3 tỷ trọng lớn nhất | ≥ 60% | ≥ 75% |
| `LIQUIDITY_DAYS` | Vị thế sau lệnh / (ρ × ADV20) | ≥ 1 ngày | ≥ 3 ngày |
| `BAND` | Giá TB kỳ vọng có vượt trần/sàn | | |
| `LOT` | Số lượng có là bội của 100 | | |
| `CASH` (mua) | Tiền ≥ `Q × P̂ × (1 + phí)` | | |
| `SELLABLE` (bán) | Cổ phiếu đã thanh toán (T+2) đủ bán | | |
| `RESTRICTED` | Mã có trong danh sách hạn chế | | |
| `DATA_QUALITY` | Dữ liệu có đủ tin cậy | `INDICATIVE_ONLY`, `STALE_BOOK_ASOF`, `VISIBLE_DEPTH_UNRELIABLE` | `DATA_MISSING` |

Giá trị ngưỡng nằm trong `configs/limits.yaml`. Khi mô phỏng, có thêm `SELF_CROSS`: từ chối nếu đang có lệnh chờ ngược chiều của cùng mã.

**Cách tính tỷ trọng sau lệnh:** mỗi mã nắm giữ được định giá theo *giá của chính nó* tại `as_of` (không lấy giá của mã đang đặt lệnh). Số lượng sau lệnh = đã thanh toán + chưa thanh toán + phần mua đang chờ + `Q` (mua) hoặc trừ `Q` (bán). `NAV = tiền sau lệnh + Σ số lượng × giá`.

*Ví dụ (giả định):* danh mục có 3 mã với tỷ trọng sau lệnh 50%, 30%, 20%. `HHI = 0,5² + 0,3² + 0,2² = 0,25 + 0,09 + 0,04 = 0,38 ≥ 0,35` → kiểm tra `POST_TRADE_HHI` = **REJECT**. Tỷ trọng một mã 50% ≥ 30% cũng REJECT; Top 3 = 100% ≥ 75% cũng REJECT.

**Danh mục thiếu:** các kiểm tra phụ thuộc danh mục trả REJECT (`PORTFOLIO_MISSING`); phần tác động và lịch thực thi vẫn được tính.

### 7.8 Ngữ cảnh toàn vẹn sổ lệnh

Nếu có PULL ở phía sẽ bị tiêu thụ trong 5 phút trước `as_of`: gắn `VISIBLE_DEPTH_UNRELIABLE` kèm số lượng và giá trị đã bị rút; đồng thời báo LIQUIDITY_TRAP đang bật, THIN_BOOK và `τ` trung vị của phía đó. Chỉ là **cờ**, không tự động cắt giảm thanh khoản dự kiến.

### 7.9 Độ mới của dữ liệu

`STALE_BOOK_ASOF` nếu: `as_of` nằm trong khoảng mất kết nối, hoặc *không mã nào* có bản tin trong 10 giây trước `as_of` (cả luồng im lặng), hoặc mã im lặng hơn 30 phút trong phiên khớp. Một mã im lặng 20 đến 40 giây trong khi luồng khoẻ **không** bị coi là cũ. `INDICATIVE_ONLY` nếu đang ATO/ATC.

### 7.10 Đầu ra

`{Q, Q_vis, pct_vis, VWAP_vis, cost_vis_bps, impact_bps:[lo,hi], cost_vnd:[lo,hi], minutes|days, flags[], checks[], inputs_echo, data_as_of, source:"NEO"}`. Lỗi đầu vào (`INVALID_INPUT`, `UNSUPPORTED_SYMBOL`) trả ngay, không qua cổng.

---

## 8. Mô phỏng khớp lệnh và TCA

### 8.1 Mô phỏng khớp

Sau khi lệnh qua cổng (PASS hoặc WARN), lệnh được "chạy" trên dữ liệu **sau** thời điểm đặt (phát lại):

- **Chỉ là taker**, chỉ trong pha khớp liên tục, nghỉ trưa thì dừng.
- **Hạn mức tham gia:** mỗi khoảng, tối đa `ρ × khối lượng thị trường` khớp trong khoảng đó, cộng dồn thành "tín dụng" và làm tròn theo lô 100. Tín dụng không bao giờ vượt tổng `ρ × KL` đã trôi qua (không nhìn trước).
- **Thanh khoản:** đi qua sổ lệnh ảo phía đối diện trong giới hạn giá và biên độ.
- **Bộ chặn thanh khoản ảo:** tại một mức giá chỉ được khớp phần *còn hiện diện* ở thời điểm sau, hoặc phần mà *thị trường đã khớp thật* tại mức đó. Phần bị từ chối là `PHANTOM_REFUSED`, tách thành `refused_at_pull` (khớp với một sự kiện PULL của module B) và `refused_cancel` (biến mất không có giao dịch, không thuộc PULL nào).
- Kết thúc khi khớp đủ hoặc hết dữ liệu khớp liên tục (`PARTIAL_EOD`).

### 8.2 Dự trữ và thanh toán

- Mua: giữ trước `R = Q × P̂_hi × (1 + phí)`; mỗi lần khớp trừ tiền `giá trị + phí`, phần giữ trước giảm tỷ lệ. Cổ phiếu mua ở trạng thái *chưa thanh toán* tới T+2 (theo lịch giao dịch).
- Bán: giữ trước cổ phiếu đã thanh toán; mỗi lần khớp cộng `giá trị − phí − thuế`.
- Tiền khả dụng = tiền − tổng dự trữ mua đang mở; số bán được = đã thanh toán − tổng dự trữ bán đang mở.

### 8.3 Phí và thuế

`phí = tỷ lệ × giá trị`; thuế bán 0,1% trên giá trị bán.

### 8.4 TCA: đo chi phí thực hiện

Với `P_dec` = mid lúc quyết định, `P_arr` = mid lúc lệnh đến sàn, `P_exec` = VWAP các lần khớp, `s` = chiều (+1/−1):

| Thành phần | Công thức | Ý nghĩa |
|---|---|---|
| **IS** (implementation shortfall) | `s × (P_exec − P_dec) / P_dec × 10⁴` bps | Tổng chi phí so với lúc quyết định |
| Trễ | `s × (P_arr − P_dec) / P_dec × 10⁴` | Giá chạy trong lúc chờ |
| Trượt đến sàn | `s × (P_exec − P_arr) / P_arr × 10⁴` | Chi phí khi khớp |
| Phí | `phí / giá trị × 10⁴` | |
| Cơ hội | `s × (P_cuối − P_dec) / P_dec × Q_chưa_khớp/Q × 10⁴` | Phần chưa khớp bỏ lỡ (Perold 1988) |

*Ví dụ (giả định):* mua, `P_dec = 100.000`, `P_exec = 100.150` → `IS = +15 bps` (tốn kém 15 bps).

### 8.5 So dự báo với thực hiện

`sai số = IS_thực − trung điểm(I_lo, I_hi)`; báo cáo MAE, độ lệch (bias), và **độ phủ** `P(I_lo ≤ IS ≤ I_hi)`. Lấy mẫu giá trị lệnh log-đều trong khoảng 0,5 đến 20 tỷ tại các thời điểm khớp liên tục ngẫu nhiên với hạt giống cố định; ô có n < 20 đánh dấu không đủ; dưới 5 phiên thì cả bảng đánh dấu `PRELIMINARY`.

> ⚠ **Thiên lệch đã biết:** phát lại là *vòng hở*: lệnh mô phỏng không làm giá sau đó dịch chuyển. Do đó IS thực hiện **không có tác động vĩnh viễn** và thiên **thấp** so với dự báo căn bậc hai (vốn đã gồm tác động vĩnh viễn). Chỉ phản hồi duy nhất được mô hình hoá là việc sổ lệnh ảo bị cạn dần. Mọi bảng độ chính xác phải ghi chú điều này.

---

## 9. Rủi ro danh mục

Danh mục mô phỏng (không phải tài khoản thật), cấu hình trong `configs/portfolio_demo.yaml`.

| Thước đo | Công thức | Đọc thế nào |
|---|---|---|
| NAV | `tiền + Σ q·P` | Giá trị ròng của danh mục |
| Tỷ trọng | `w = q·P / NAV` | Mỗi mã chiếm bao nhiêu |
| HHI | `Σ w²` | Độ tập trung; 1/số mã nếu chia đều, 1 nếu dồn một mã |
| Top-K | tổng K tỷ trọng lớn nhất | |
| Số ngày thanh khoản | `LD = \|q\|·P / (ρ · ADV20_vnd)` | Cần bao nhiêu ngày giao dịch (ở ρ) để thoát vị thế |

**Stress thị trường.** `β` của mỗi mã = hệ số góc hồi quy (OLS) lợi suất log ngày của mã theo lợi suất VN30 (mục tiêu 120 phiên từ SSI). Dưới 60 cặp quan sát: `β = 1` kèm cờ `BETA_DEFAULT`; từ 60 đến 119: ước lượng kèm `BETA_SHORT`. Sốc −5%, −10%, −15% của thị trường cho `ΔNAV = Σ q·P·β·sốc`.

**Stress thanh khoản.** Spread ×2: chi phí thoát thêm `Σ |q|·P·spread_bps/2/10⁴`.

*Ví dụ (giả định):* nắm 1 tỷ VND một mã có β = 1,2; thị trường −10% → `ΔNAV ≈ 1 tỷ × 1,2 × (−10%) = −120 triệu`.

---

## 10. Basis hợp đồng tương lai

Basis cho biết hợp đồng tương lai VN30F1M đang đắt hay rẻ so với chỉ số VN30 (phản ánh chi phí giữ, kỳ vọng và ma sát chênh lệch giá).

- Căn thẳng hàng theo bar; nếu một chân cũ hơn 30 giây thì "không có" + `STALE_LEG`.
- `basis_điểm = F − I`; `basis_bps = basis_điểm / I × 10⁴`.
- `carry quy năm = (basis_điểm / I) × 365 / max(T, 1)`, `T` = số ngày đến đáo hạn.
- Phân vị của `basis_bps` so với các phiên trước có cùng vị trí trong vòng đời hợp đồng (T ≤ 3, 4 đến 10, > 10 ngày).
- Cảnh báo `BASIS_EXTREME`: phân vị ≥ 0,975 hoặc ≤ 0,025 trong ≥ 3 bar liên tiếp **và** khối lượng hợp đồng ≥ trung vị khung giờ đó; cooldown 15 phút.

*Ví dụ (giả định):* `F = 1.250,0`, `I = 1.245,0`, `T = 10` ngày. `basis = 5,0` điểm = 40,2 bps; `carry = (5/1245) × 365/10 ≈ 14,7%/năm`.

---

## 11. Đối soát NEO với SSI

Mỗi mã, mỗi phiên, so giá đóng cửa, tổng khối lượng, tổng giá trị, giá trị ngoại mua/bán: `lệch = |NEO − SSI| / max(|SSI|, ε)`. Dung sai: giá 0 tick, khối lượng 0,5%, giá trị 0,5%, ngoại 2%; theo từng phút: khối lượng cộng dồn 1% (lệch căn chỉnh thời gian ± 1 bar). **NEO luôn là nguồn chính**; SSI chỉ để kiểm tra chéo. Hiện chạy bằng `scripts/recon_neo_ssi.py`.

---

## 12. Nguồn gốc các ngưỡng

Mọi ngưỡng nằm trong `configs/analytics.yaml` và `configs/limits.yaml`; báo cáo kiểm chứng chạy phân tích độ nhạy trên một lưới ngưỡng.

| Ngưỡng | Giá trị | Cơ sở |
|---|---|---|
| Robust z đột biến | 3,5 | Quy ước modified-z của Iglewicz & Hoaglin |
| CUSUM `k`, `h` | 0,5; 4 | Thiết kế ARL chuẩn để phát hiện dịch chuyển 1σ |
| Cắt z cho CUSUM | ±5 | CUSUM robust (Hawkins & Olwell 1998) |
| Sàn thang đo ΔNFV | 50 triệu VND | Mức nhiễu của dòng ngoại phút yên ắng |
| "Âm thầm" `c` | 1,0 × σ_run | Giá dịch chuyển trong phạm vi một độ lệch chuẩn bình thường |
| Tỷ trọng ngoại tối thiểu cho STEALTH | phân vị 0,6 | Ngoại phải chiếm phần đáng kể |
| Tường lớn | ≥ phân vị 90 | Quy ước thực hành; có phân tích độ nhạy |
| PULL | huỷ ≥ 80%, xác nhận 1 giây | Quy ước thực hành; có phân tích độ nhạy |
| LIQUIDITY_TRAP | ≥ 2 PULL / 5 phút, `zCR ≥ 3` | Quy ước thực hành |
| Tỷ lệ tham gia ρ | 10% | Trần tham gia thường dùng của tổ chức |
| κ | 0,5 đến 1,0 | Khoảng thực nghiệm của luật căn bậc hai trong văn liệu |
| Baseline | 10 phiên, tối thiểu 5, cửa sổ ± 2 phút | Cân bằng độ mới và cỡ mẫu |

---

## 13. Cách đọc một tín hiệu cho đúng

1. **Luôn xem cờ chất lượng trước con số.** `WARMUP_SAME_SESSION`, `STALE_BOOK_ASOF`, `FLAT_PROFILE`, `PROVISIONAL`, `DEGENERATE_BASELINE` đều nói "con số này kém chắc chắn".
2. **Một cảnh báo là dấu hiệu, không phải kết luận.** STEALTH_ACCUMULATION không nói "sẽ tăng giá"; nó nói "ngoại đang mua đều mà giá chưa phản ứng".
3. **Đọc số kèm ngưỡng.** Mỗi cảnh báo nêu giá trị, ngưỡng và bội số ngưỡng.
4. **Pre-trade cho khoảng, không cho điểm.** Dùng `I_hi` để chuẩn bị phương án xấu.
5. **Nhớ giới hạn dữ liệu.** Sổ lệnh 3 mức không thấy lệnh đơn lẻ; số phiên còn ít nên mọi thống kê là mẫu nhỏ.
6. **TCA thiên thấp** vì phát lại là vòng hở.

---

## 14. Bảng thuật ngữ

| Thuật ngữ | Nghĩa |
|---|---|
| **ADV20** | Thanh khoản trung bình 20 phiên (giá trị khớp trung bình ngày) |
| **ATO / ATC** | Khớp lệnh định kỳ xác định giá mở cửa / đóng cửa |
| **Bar** | Khung thời gian cố định (15 giây, 1 phút) gom dữ liệu |
| **Basis** | Chênh lệch giữa giá hợp đồng tương lai và chỉ số |
| **bps** | Điểm cơ bản; 1 bps = 0,01% |
| **CUSUM** | Tổng tích luỹ để phát hiện dịch chuyển bền |
| **HHI** | Chỉ số tập trung Herfindahl–Hirschman, `Σ w²` |
| **IS** | Implementation shortfall: chênh lệch giữa giá thực hiện và giá lúc quyết định |
| **κ** | Hệ số của mô hình tác động căn bậc hai |
| **MAD** | Độ lệch tuyệt đối trung vị |
| **NAV** | Giá trị tài sản ròng của danh mục |
| **NFV** | Giá trị ròng khối ngoại (mua trừ bán) |
| **OBI / WOBI** | Mất cân bằng sổ lệnh (có/không trọng số theo mức) |
| **OFI** | Mất cân bằng dòng lệnh |
| **PULL** | Rút bức tường lệnh lớn khi giá đến gần |
| **REPRICE** | Dời bức tường sang giá tích cực hơn |
| **ρ** | Tỷ lệ tham gia tối đa vào khối lượng thị trường |
| **Room ngoại** | Hạn mức sở hữu nước ngoài còn lại |
| **Robust z** | Điểm z dùng trung vị và MAD |
| **Sweep** | Lệnh quét hết hàng đợi giá tốt nhất |
| **Tick** | Bước giá nhỏ nhất |
| **TCA** | Phân tích chi phí giao dịch |
| **VWAP** | Giá trung bình theo khối lượng |

---

## 15. Tài liệu tham khảo

- Almgren, R., Thum, C., Hauptmann, E., Li, H. (2005). *Direct estimation of equity market impact.* Risk.
- Cont, R., Kukanov, A., Stoikov, S. (2014). *The price impact of order book events.* Journal of Financial Econometrics.
- Foucault, T., Kadan, O., Kandel, E. (2005). *Limit order book as a market for liquidity.* Review of Financial Studies.
- Froot, K., O'Connell, P., Seasholes, M. (2001). *The portfolio flows of international investors.* Journal of Financial Economics.
- Hawkins, D., Olwell, D. (1998). *Cumulative Sum Charts and Charting for Quality Improvement.* Springer.
- Iglewicz, B., Hoaglin, D. (1993). *How to Detect and Handle Outliers.* ASQC.
- Large, J. (2007). *Measuring the resiliency of an electronic limit order book.* Journal of Financial Markets.
- Lee, C., Ready, M. (1991). *Inferring trade direction from intraday data.* Journal of Finance.
- Page, E. S. (1954). *Continuous inspection schemes.* Biometrika.
- Perold, A. (1988). *The implementation shortfall: paper versus reality.* Journal of Portfolio Management.
- Richards, A. (2005). *Big fish in small ponds: the trading behavior and price impact of foreign investors in Asian emerging equity markets.* Journal of Financial and Quantitative Analysis.
- Tóth, B., Lempérière, Y., Deremble, C., de Lataillade, J., Kockelkoren, J., Bouchaud, J.-P. (2011). *Anomalous price impact and the critical nature of liquidity in financial markets.* Physical Review X.
