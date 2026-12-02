# Hướng dẫn sử dụng Undercurrent

🇻🇳 Tiếng Việt · [🇬🇧 English](USER_GUIDE.en.md)

Hướng dẫn này dành cho **người chưa từng dùng** Undercurrent. Bạn không cần biết lập trình. Nếu cần hiểu *vì sao* một con số có nghĩa, đọc thêm [`FINANCE_LOGIC.md`](FINANCE_LOGIC.md).

> **Công cụ phân tích học thuật, không phải khuyến nghị đầu tư.** Không có lệnh nào được gửi ra thị trường. Mọi "lệnh" trong sản phẩm là lệnh mô phỏng.

---

## Mục lục

1. [Chọn cách dùng](#1-chọn-cách-dùng)
2. [Làm quen với màn hình](#2-làm-quen-với-màn-hình)
3. [Tình huống 1: khối ngoại có đang gom?](#3-tình-huống-1-khối-ngoại-có-đang-gom)
4. [Tình huống 2: sổ lệnh có đáng tin?](#4-tình-huống-2-sổ-lệnh-có-đáng-tin)
5. [Tình huống 3: đặt lệnh 10 tỷ tốn bao nhiêu?](#5-tình-huống-3-đặt-lệnh-10-tỷ-tốn-bao-nhiêu)
6. [Hậu giao dịch: lệnh mô phỏng, danh mục, đánh giá](#6-hậu-giao-dịch-lệnh-mô-phỏng-danh-mục-đánh-giá)
7. [Rủi ro](#7-rủi-ro)
8. [Vận hành (bản cục bộ)](#8-vận-hành-bản-cục-bộ)
9. [Dùng API trực tiếp](#9-dùng-api-trực-tiếp)
10. [Dùng dòng lệnh](#10-dùng-dòng-lệnh)
11. [Đọc cờ chất lượng](#11-đọc-cờ-chất-lượng)
12. [Khắc phục sự cố](#12-khắc-phục-sự-cố)
13. [Câu hỏi thường gặp](#13-câu-hỏi-thường-gặp)

---

## 1. Chọn cách dùng

| Bạn là | Cách dùng | Mất bao lâu |
|---|---|---|
| Người xem, giảng viên, nhà tuyển dụng | **Bản công khai:** mở https://undercurrent-roan.vercel.app | 0 phút cài đặt |
| Người muốn chạy thử, đọc mã | **Chạy cục bộ** bằng dữ liệu mẫu (xem [`README.md`](../README.md#8-bắt-đầu-nhanh)) | khoảng 10 đến 15 phút |
| Chủ dự án | **LIVE** trên EC2 (xem [`DEPLOY.md`](DEPLOY.md)) | |

**Khác biệt giữa bản công khai và bản cục bộ**

| | Công khai | Cục bộ |
|---|---|---|
| Xem A, B, C, rủi ro, danh mục, lệnh mô phỏng | Có | Có |
| Chạy pre-trade (tính toán) | Có | Có |
| Đặt lệnh mô phỏng, huỷ lệnh mô phỏng | **Không** (chỉ đọc) | Có |
| Không gian Vận hành (DQ, pipeline) | Ẩn | Có |
| Danh sách pre-trade bị từ chối ở màn hình Rủi ro | Trống (báo rõ trên màn hình) | Có |
| Dữ liệu | 10 phiên đã khoá (2026-11-16 đến 2026-11-30) | Tuỳ CSDL của bạn |

---

## 2. Làm quen với màn hình

```text
┌ Thanh menu: Undercurrent · Phiên · Giao diện · Ngôn ngữ · Làm mới ────────────────┐
├ Thanh ngữ cảnh: chọn ngày phiên · khung giờ (slot) · mã ─────────────────────────┤
│ ┌ Không gian: Giao dịch | Hậu giao dịch | Rủi ro | Vận hành ┐                      │
│ │ Cây module (trái)   │   Khu làm việc (giữa, các tab, có thể chia/kéo)          │ │
│ └──────────────────────────────────────────────────────────────────────────────┘ │
├ Thanh trạng thái: chế độ REPLAY/LIVE · NEO · SSI · data_as_of · DQ · mã cấu hình ─┤
└───────────────────────────────────────────────────────────────────────────────────┘
```

**Thao tác cơ bản**

| Việc | Làm thế nào |
|---|---|
| Đổi ngôn ngữ (Việt/Anh) | Menu **Ngôn ngữ** |
| Đổi giao diện sáng/tối | Menu **Giao diện** |
| Chọn phiên | Thanh ngữ cảnh → ô chọn ngày, hoặc menu **Phiên → Phiên đầy đủ mới nhất** |
| Chọn mã | Thanh ngữ cảnh (cả mã tìm trên bảng) |
| Chuyển nhanh sang module | `Ctrl+K` (macOS: `⌘K`) mở bảng lệnh, gõ tên module |
| Xuất biểu đồ | Menu **Xuất biểu đồ đang chọn (PNG)** |
| Xem thời gian của dữ liệu | Thanh trạng thái → `data_as_of` (luôn theo GMT+7) |

**Bốn không gian làm việc**

| Không gian | Module |
|---|---|
| **Giao dịch** (Front) | Tổng quan · Dòng ngoại · Toàn vẹn sổ lệnh · Trước giao dịch |
| **Hậu giao dịch** (Back) | Lệnh mô phỏng (Blotter/TCA) · Danh mục · Đánh giá batch |
| **Rủi ro** (Risk) | Tổng quan rủi ro (cùng Dòng ngoại và Toàn vẹn sổ lệnh) |
| **Vận hành** (Ops) | Chất lượng dữ liệu · Pipeline · Phương pháp & giới hạn |

**Quy ước màu và ký hiệu** (đúng theo bảng điện Việt Nam; màu không đứng một mình mà luôn kèm dấu ▲ ▼ hoặc hình dạng)

- Xanh = tăng · Đỏ = giảm · Vàng = tham chiếu · Tím = trần · Xanh dương = sàn.
- Mức độ: **Thông tin** (vòng) · **Chú ý** (chấm vàng) · **Cảnh báo** (tam giác cam) · **Từ chối** (vuông đỏ).
- Dữ liệu thiếu hiển thị chữ ("Không có dữ liệu cho phiên này"), **không bao giờ là số 0**.

---

## 3. Tình huống 1: khối ngoại có đang gom?

**Mục tiêu:** tìm các mã mà ngoại đang mua (hoặc bán) đều đặn mà giá chưa phản ứng.

1. Mở không gian **Giao dịch**, chọn một phiên ở thanh ngữ cảnh.
2. Vào **Tổng quan**: xem dòng ngoại cả thị trường theo phút, và danh sách **Cảnh báo mới nhất**. Lọc theo mức độ bằng ô **Mức cảnh báo**.
3. Vào **Dòng ngoại**:
   - **Bảng xếp hạng:** ưu tiên theo loại (gom âm thầm → quyết liệt → chung), rồi theo CUSUM mạnh nhất. Hai ô *CUSUM S⁺ mạnh nhất* và *S⁻ mạnh nhất* cho thấy mã mua và bán nổi bật.
   - Kéo **khung giờ (slot)** để xem trạng thái tại từng phút trong phiên.
   - Chọn một mã: biểu đồ **Dòng ròng 1 phút** và **Cảnh báo theo mã**.
4. Đọc một cảnh báo: mỗi dòng nêu **loại**, **số tiền ròng và số phút** của chuỗi, **giá trị CUSUM so với ngưỡng**, và **bội số ngưỡng**.

**Cách đọc nhãn**

| Nhãn | Hiểu là |
|---|---|
| Gom âm thầm (STEALTH_ACCUMULATION) | Ngoại mua đều, tỷ trọng ngoại cao, giá gần như đứng yên |
| Gom quyết liệt (AGGRESSIVE_ACCUMULATION) | Giá đã chạy theo dòng mua |
| Gom chung (ACCUMULATION) | Mua đều nhưng chưa đủ điều kiện hai loại trên |
| Phân phối (…DISTRIBUTION) | Tương tự nhưng phía bán |
| Tín hiệu hai chiều (MIXED) | Mua và bán đều có chuỗi; không kết luận hướng |
| Giá ngược chiều (ABSORPTION) | Ngoại gom nhưng giá vẫn giảm: có bên khác bán mạnh hơn |
| Đột biến (FLOW_SPIKE) | Một phút bất thường nhưng chưa thành chuỗi |

> **Nhớ:** hiện mọi cảnh báo ở module này mang cờ `WARMUP_SAME_SESSION` (so với lịch sử *trong cùng phiên*), nên mức nghiêm trọng bị giới hạn ở "Thông tin". Xem [`LIMITATIONS.md`](LIMITATIONS.md). Dùng kết quả để *chọn mã đáng xem kỹ hơn*, không dùng để ra quyết định mua bán.

---

## 4. Tình huống 2: sổ lệnh có đáng tin?

**Mục tiêu:** biết ba bước giá hiển thị có phải thanh khoản thật.

1. Vào **Toàn vẹn sổ lệnh** (không gian Giao dịch).
2. **Xếp hạng:** những mã đang có cờ bẫy thanh khoản tại khung giờ đang chọn. Nếu trống, thông báo "Không có bẫy thanh khoản đang mở ở khung giờ này".
3. Chọn một mã, xem:
   - **Giá 1 phút + sự kiện:** đường giá kèm các dấu PULL, REPRICE, SWEEP, STALE. Lọc từng loại bằng nút *Quét (Sweep)* và *Cũ (Stale)*.
   - **Địa hình thanh khoản:** bề mặt độ sâu theo thời gian và mức giá (3D hoặc bản đồ nhiệt 2D).
   - **Danh sách sự kiện** → nhấp một sự kiện để mở **Trình soi sự kiện**: ảnh chụp sổ lệnh **trước** và **sau**, bên **mua/bán**, số lượng, giá trị.
4. Bật **Cả ngày** hoặc **Cửa sổ slot** để xem toàn phiên hay chỉ quanh khung giờ.

**Cách đọc**

| Thấy | Nghĩa |
|---|---|
| **PULL** | Bức tường lệnh lớn bị rút khi giá đến gần (dấu hiệu thanh khoản ảo) |
| **REPRICE** | Bức tường dời sang giá tích cực hơn; *không* phải rút |
| **SWEEP** | Một lệnh quét hết hàng đợi giá tốt nhất |
| **Stale book / phút** | Số lần sổ lệnh nhấp nháy bị loại (chỉ báo chất lượng dữ liệu) |
| **LIQUIDITY_TRAP** | ≥ 2 PULL cùng phía trong 5 phút và tỷ lệ huỷ bất thường |

> Đây là **dấu hiệu mô tả**, không phải bằng chứng thao túng: dữ liệu chỉ có 3 mức giá, không thấy lệnh đơn lẻ.

---

## 5. Tình huống 3: đặt lệnh 10 tỷ tốn bao nhiêu?

**Mục tiêu:** biết chi phí, thời gian và vi phạm hạn mức *trước khi* đặt.

1. Mở **Trước giao dịch** (Giao dịch → Pre-trade). Khi chưa chạy, màn hình hiện **Ngữ cảnh tại as_of**: vị thế danh mục và dữ liệu sổ lệnh.
2. Điền biểu mẫu:

| Ô | Ý nghĩa | Lưu ý |
|---|---|---|
| **Mã** | Cổ phiếu cần giao dịch | Phải thuộc danh mục theo dõi (VN30); hợp đồng tương lai không hỗ trợ |
| **Chiều** | Mua / Bán | |
| **Giá trị** hoặc **Số lượng** | Chọn **một** trong hai | Số lượng phải là bội của 100; giá trị phải > 0 |
| **Giá giới hạn** | Tuỳ chọn; đây là giá giới hạn *của lệnh*, không phải giá trần sàn | Phải đúng bước giá và trong biên độ phiên |
| **Tỷ lệ tham gia ρ** | Mặc định 0,10 (10% khối lượng thị trường) | Nút ± đổi 0,05 |
| **Danh mục** | Danh mục mô phỏng dùng cho kiểm tra hạn mức | |
| **Thời điểm as-of** | Lấy từ ngày và khung giờ ở thanh ngữ cảnh | Muốn đổi, đổi ở thanh ngữ cảnh |

3. Bấm **Chạy pre-trade (chi phí tác động + cổng hạn mức)**.

**Đọc kết quả, từ trên xuống**

| Khối | Nội dung | Cách hiểu |
|---|---|---|
| **Tóm tắt** | Số lượng lệnh, số lượng khớp ngay trong sổ lệnh hiển thị (**% sổ lệnh hiển thị**), **Lệnh / độ sâu hiển thị** | Nếu lệnh gấp nhiều lần độ sâu hiển thị, phần lớn phải khớp dần |
| **Khoảng tác động (bps)** và **Chi phí (VND)** | `Tác động thấp` đến `Tác động cao` (κ = 0,5 đến 1,0) | Dùng **mốc cao** để chuẩn bị tình huống xấu |
| **Ước tính số phút / số ngày** | Thời gian nếu giữ tham gia ≤ ρ | Hơn một phiên thì hiện số ngày |
| **Đi qua sổ lệnh (Walk the book)** | Từng mức giá, số lượng khớp, VWAP | Thấy ngay lệnh "ăn" đến mức nào |
| **Kiểm tra hạn mức** | 12 kiểm tra, mỗi dòng có **giá trị đo**, **ngưỡng**, **PASS/WARN/REJECT** và lý do | Kết quả chung là kiểm tra tệ nhất |
| **Cờ** | `VISIBLE_DEPTH_UNRELIABLE`, `FLAT_PROFILE`, `STALE_BOOK_ASOF`, `MULTI_DAY`, `BAND_BREACH_LIKELY`, … | Xem mục 11 |
| **Đường cong chi phí** | Tác động theo giá trị lệnh, kèm vạch ngưỡng WARN/REJECT | Xem chi phí tăng thế nào khi tăng cỡ lệnh |
| **Bề mặt chi phí** | Tác động theo giá trị lệnh × giờ trong ngày (3D hoặc nhiệt 2D) | Chọn thời điểm đặt lệnh rẻ hơn |

4. **(Chỉ bản cục bộ)** Nếu kết quả là PASS hoặc WARN, bấm **Đặt lệnh mô phỏng**. Hộp xác nhận nhắc: *"Lệnh mô phỏng, sẽ không gửi ra thị trường."* Lệnh REJECT không vào hàng chờ. Bản công khai ẩn nút này.

**Một ví dụ đọc thật** (VIC, 2026-11-16 13:04, mua 10 tỷ): lệnh là 40.300 cổ phiếu, nhưng sổ lệnh hiển thị chỉ khớp được 7.500 (18,6%). Phần đáng kể (6.900 cổ phiếu ở mức 3) bị rút ~34,5 giây sau; pre-trade lúc 13:04:38 gắn cờ độ sâu hiển thị không đáng tin. Chi tiết tính toán: [`FINANCE_LOGIC.md`](FINANCE_LOGIC.md#73-bước-2-đi-qua-sổ-lệnh-hiển-thị).

---

## 6. Hậu giao dịch: lệnh mô phỏng, danh mục, đánh giá

### 6.1 Lệnh mô phỏng và TCA (Blotter)

Bảng **Lệnh mô phỏng** liệt kê mọi lệnh đã mô phỏng. Chọn một lệnh để xem:

- **Khớp theo thời gian:** các lần khớp con và giá khớp so với giá lúc đến sàn.
- **IS (bps), Phí (VND), Số lượng bị từ chối và lý do:** thanh khoản vừa biến mất mà không có giao dịch bị từ chối (`PHANTOM_REFUSED`), tách thành "tại PULL" và "huỷ".
- **Dải dự báo so với thực hiện:** IS thực hiện so với `[I_lo, I_hi]`.
- **Tóm tắt Blotter:** số lệnh, IS trung bình, tỷ lệ bị từ chối.

> **Lưu ý khi đọc:** TCA ở đây thiên **thấp** vì phát lại là vòng hở (lệnh mô phỏng không làm giá sau đó dịch chuyển). Xem [`LIMITATIONS.md`](LIMITATIONS.md).

### 6.2 Danh mục mô phỏng

Hiển thị **tiền (VND)**, **đã thanh toán**, **chưa thanh toán T+2**, **dự trữ** (tiền hoặc cổ phiếu đang giữ cho lệnh mở), NAV, tỷ trọng và các thước đo tập trung (HHI, Top-K). Danh mục là hư cấu (`configs/portfolio_demo.yaml`), không phải tài khoản thật.

### 6.3 Đánh giá batch

Kết quả chạy hàng loạt lệnh mô phỏng (lấy mẫu ngẫu nhiên giá trị lệnh và thời điểm, hạt giống cố định) để đo **độ chính xác của dự báo chi phí**: MAE, độ lệch, độ phủ khoảng, theo nhóm tỷ lệ tham gia và nhóm giá trị. Ô có n < 20 bị đánh dấu không đủ; dưới 5 phiên cả bảng là `PRELIMINARY`.

---

## 7. Rủi ro

**Tổng quan rủi ro** gom các nhìn nhanh cho người quản trị rủi ro:

- Tỷ trọng và **hạn mức** của danh mục (đo so với ngưỡng cảnh báo/từ chối).
- **Lệnh pre-trade bị từ chối** (chỉ bản cục bộ; bản công khai không lưu lệnh của người xem và nói rõ điều đó).
- **Cảnh báo A/B trên các mã đang nắm giữ.**
- **Tiền mặt và T+2:** bao nhiêu đã thanh toán, bao nhiêu chưa.
- Stress: sốc thị trường −5/−10/−15% qua β, và stress thanh khoản (spread ×2).

---

## 8. Vận hành (bản cục bộ)

| Module | Dùng để |
|---|---|
| **Chất lượng dữ liệu (DQ)** | Số bản tin nhận được, độ trễ p50/p95/p99, số lần đứt kết nối, số khoảng trống, số lần làm mới token, danh sách vấn đề theo loại |
| **Pipeline** | Từng giai đoạn chạy (ssi, ingest, engine): trạng thái, thời gian, băm, trạng thái khoá |
| **Phương pháp & giới hạn** | Trang phương pháp hai ngôn ngữ, lấy giá trị ngưỡng trực tiếp từ cấu hình |

Thanh trạng thái luôn hiển thị: chế độ (Phát lại / Thời gian thực), số bản tin NEO đã chấp nhận, DQ của phiên đang chọn, `data_as_of`, 8 ký tự đầu của mã băm cấu hình, độ trễ API.

---

## 9. Dùng API trực tiếp

Mọi dữ liệu giao diện dùng đều có trên REST (tiền tố `/v1`). Ví dụ (thay địa chỉ bằng API của bạn; bản công khai chỉ cho phép đọc và `POST /v1/pretrade`):

```bash
BASE=http://127.0.0.1:8000

curl -s $BASE/v1/mode                     # chế độ chạy
curl -s $BASE/v1/sessions                 # danh sách phiên
curl -s $BASE/v1/health                   # sức khoẻ dữ liệu
curl -s $BASE/v1/foreign/2026-11-16       # dòng ngoại một phiên
curl -s $BASE/v1/book/2026-11-16          # sổ lệnh một phiên
curl -s $BASE/v1/dq/2026-11-16            # chất lượng dữ liệu

# pre-trade: mua 10 tỷ VIC tại một thời điểm (as_of là bắt buộc, kèm múi giờ)
curl -s -X POST $BASE/v1/pretrade -H 'Content-Type: application/json' \
     -d '{"symbol":"VIC","side":"BUY","notional":10000000000,
          "as_of":"2026-11-16T13:04:03.386+07:00"}'
```

- Lỗi tham số trả `422 BAD_PARAM` kèm thông báo vi/en nêu tên tham số (không lặp lại giá trị bạn nhập).
- Bản công khai: đọc 600 lượt/phút/IP, tính toán 30 lượt/phút/IP; vượt thì `429`. Hàng chờ tính toán đầy thì `503`.
- Danh sách đầy đủ endpoint: [`PUBLIC_API_AUDIT.md`](PUBLIC_API_AUDIT.md). Thân yêu cầu pre-trade gồm: `symbol`, `side` (`BUY`/`SELL`), `as_of` (bắt buộc) và **đúng một** trong `notional` hoặc `quantity`; tuỳ chọn `limit`, `rho`, `portfolio`.

---

## 10. Dùng dòng lệnh

| Việc | Lệnh |
|---|---|
| Báo cáo dòng ngoại một phiên | `make foreign-report DATE=2026-11-16` |
| Báo cáo sổ lệnh một phiên | `make book-report DATE=2026-11-16` |
| Soi một sự kiện sổ lệnh | `make book-inspect DATE=2026-11-16 EVENT_ID=2464` |
| Báo cáo chất lượng dữ liệu | `make dq-report DATE=2026-11-16` |
| Pre-trade bằng dòng lệnh | `make pretrade DATE=2026-11-16 NOTIONAL=10000000000 SYMBOL=VIC` |
| Đánh giá TCA hàng loạt | `make batch-eval DATES="2026-11-16 2026-11-17" N=100 SEED=42` |
| Kiểm tra khoá kết quả | `uv run python scripts/verify_locks.py` |

Các lệnh ghi vào CSDL (ví dụ `make replay`) chỉ nên chạy trên CSDL cục bộ của bạn.

---

## 11. Đọc cờ chất lượng

Cờ luôn hiện cạnh con số. Quy tắc: **thấy cờ thì giảm mức tin cậy**.

| Cờ | Nghĩa | Bạn nên |
|---|---|---|
| `WARMUP_SAME_SESSION` | Baseline chỉ gồm dữ liệu cùng phiên | Dùng để chọn mã xem kỹ, không để ra quyết định |
| `WARMUP_BASELINE` | Chưa đủ 5 phiên trước, dùng baseline gộp | Như trên |
| `DEGENERATE_BASELINE` / `INSUFFICIENT_BASELINE` | Baseline quá phẳng / quá ít điểm | Bỏ qua z của khung đó |
| `SIGMA_FROM_DAILY` / `NO_SIGMA` | Ước lượng biến động từ lịch sử ngày / không có | `NO_SIGMA` thì không có phân loại |
| `PROVISIONAL` | Số cả ngày tạm tính, chờ SSI chốt | Chờ |
| `ROOM_TIGHT` | Room ngoại gần cạn | Tín hiệu gom kém ý nghĩa |
| `STALE_BOOK_ASOF` | Sổ lệnh có thể đã cũ tại thời điểm xét | Thận trọng với kết quả pre-trade |
| `INDICATIVE_ONLY` | Đang ATO/ATC, sổ lệnh chỉ là chỉ báo | Đừng dựa vào độ sâu |
| `VISIBLE_DEPTH_UNRELIABLE` | Vừa có PULL ở phía sẽ bị tiêu thụ | Giả định ít thanh khoản hơn hiển thị |
| `FLAT_PROFILE` | Lịch thực thi dùng khối lượng phẳng, không phải hình chữ U | Ước lượng thời gian thô |
| `MULTI_DAY` | Một phiên không đủ | Xem số ngày ước tính |
| `BAND_BREACH_LIKELY` | Giá trung bình kỳ vọng có thể chạm trần/sàn | Giảm cỡ lệnh |
| `PORTFOLIO_MISSING` | Thiếu danh mục | Các kiểm tra phụ thuộc danh mục sẽ REJECT |
| `AMBIGUOUS_EXEC` | Khoảng khớp lệnh không giải thích được | Hệ thống không ghi huỷ cho khoảng đó |
| `STALE_BOOK` (DQ) | Sổ lệnh nhấp nháy đã bị loại | Không cần làm gì |
| `CORPORATE_ACTION_REBASE` | SSI viết lại lịch sử giá | Chờ tải lại xong |

---

## 12. Khắc phục sự cố

| Triệu chứng | Nguyên nhân thường gặp | Cách xử lý |
|---|---|---|
| Màn hình báo "API mất kết nối" | API chưa chạy hoặc sai cổng | Chạy `make api` (cổng 8000); với giao diện cục bộ, `npm run dev` đã proxy `/v1` về `127.0.0.1:8000` |
| "Không có dữ liệu cho phiên này" | CSDL chưa có phiên đó | Chạy `make replay DATE=… BRONZE_ROOT=…` trên CSDL mới, hoặc chọn phiên khác |
| Danh sách phiên trống | CSDL mới, chưa replay | Như trên; kiểm tra `curl $BASE/v1/sessions` |
| Không thấy nút đặt lệnh mô phỏng | Đang ở bản công khai | Bình thường; chạy cục bộ |
| Huỷ lệnh mô phỏng bị từ chối | Thiếu `UC_API_KEY` trong `.env` | Đặt giá trị khác rỗng rồi khởi động lại API và `npm run dev` |
| `422 BAD_PARAM` | Tham số sai (ngày, mã, số lượng) | Đọc thông báo: nêu tên tham số |
| `429` / `503` | Vượt giới hạn tần suất / hàng chờ tính toán đầy | Chờ vài giây rồi thử lại |
| Pre-trade báo `UNSUPPORTED_SYMBOL` | Mã là hợp đồng tương lai hoặc không thuộc danh mục ngày đó | Chọn mã VN30 |
| Pre-trade báo `INVALID_INPUT` | Nhập cả giá trị lẫn số lượng, số lượng không bội 100, hoặc giá trị ≤ 0 | Sửa theo thông báo |
| Số liệu cục bộ khác bản công khai | Lát dữ liệu mẫu rất ngắn, nên nhiều cờ khởi động | Dùng bản công khai để xem đầy đủ |
| `make replay` báo lỗi bảng không tồn tại | Chưa tạo lược đồ cho CSDL mới | `uv run alembic upgrade head` |

---

## 13. Câu hỏi thường gặp

**Hệ thống có đặt lệnh thật không?** Không, và không có đường nào làm vậy. Mã nguồn không có client đặt lệnh và có test chặn mọi đường dẫn giao dịch của NEO.

**Đây có phải khuyến nghị mua bán không?** Không. Đây là công cụ phân tích học thuật. Mọi kết quả là dấu hiệu kèm giới hạn.

**Vì sao đa số cảnh báo A chỉ ở mức "Thông tin"?** Vì baseline hiện so với lịch sử *cùng phiên* (cờ `WARMUP_SAME_SESSION`). Khi baseline theo khung giờ từ các phiên trước được nối vào, mức này sẽ thay đổi (và các phiên khoá phải khoá lại).

**Vì sao pre-trade cho một khoảng chi phí thay vì một số?** Vì hệ số κ lấy từ văn liệu, chưa hiệu chỉnh trên dữ liệu thực hiện của hệ thống. Khoảng nói thật về mức không chắc chắn.

**Vì sao dữ liệu chỉ có 10 phiên?** Collector bắt đầu thu từ giữa tháng 11/2026 và dữ liệu thị trường không phân phối lại được; các phiên được khoá để kết quả kiểm chứng được.

**Sao số liệu của một phiên không đổi dù tôi chạy lại?** Đó là chủ đích: phát lại tất định và khoá bằng băm. Nếu số đổi, `verify_locks` sẽ nói đổi do đầu vào hay do logic.

**Tôi có thể dùng dữ liệu NEO/SSI trong repo không?** Repo chỉ có mẫu nhỏ để chạy thử. Dữ liệu thị trường thuộc về nhà cung cấp và không được phân phối lại.

**Tôi thấy lỗi hoặc có góp ý?** Báo cho chủ dự án, kèm ngày phiên, mã, và ảnh chụp màn hình *không chứa khoá, token hay địa chỉ IP máy chủ*.
