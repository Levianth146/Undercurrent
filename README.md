<div align="center">

# Undercurrent · Mạch Ngầm

**Nhìn thấy thứ đang chạy bên dưới giá.**
Nền tảng cấu trúc thị trường và rủi ro thực thi cho cổ phiếu Việt Nam.

[🇻🇳 Tiếng Việt](README.md) · [🇬🇧 English](README.en.md) · [Demo công khai](https://undercurrent-roan.vercel.app) · [Hướng dẫn sử dụng](docs/USER_GUIDE.md) · [Kiến trúc](docs/ARCHITECTURE.md) · [Logic tài chính](docs/FINANCE_LOGIC.md)

![Giao dịch](docs/img/trade.png)

</div>

> **Công cụ phân tích học thuật, không phải khuyến nghị đầu tư.** Undercurrent **không bao giờ đặt lệnh thật** và không dự báo giá. Mọi lệnh trong hệ thống đều là lệnh mô phỏng.
>
> Đồ án cá nhân cuối kỳ, học phần *Gói phần mềm ứng dụng cho tài chính 1*, chủ đề "Thử thách đổi mới công nghệ tài chính với NEO API/SSI".

---

## Mục lục

1. [Sản phẩm này là gì](#1-sản-phẩm-này-là-gì)
2. [Điểm nhấn](#2-điểm-nhấn)
3. [Ba câu hỏi, ba module](#3-ba-câu-hỏi-ba-module)
4. [Một vòng quanh sản phẩm](#4-một-vòng-quanh-sản-phẩm)
5. [Bóc tách từng lớp](#5-bóc-tách-từng-lớp)
6. [Luồng kỹ thuật vận hành](#6-luồng-kỹ-thuật-vận-hành)
7. [Logic tài chính](#7-logic-tài-chính)
8. [Bắt đầu nhanh](#8-bắt-đầu-nhanh)
9. [Cấu hình](#9-cấu-hình)
10. [Cấu trúc thư mục](#10-cấu-trúc-thư-mục)
11. [Kiểm thử và khoá kết quả](#11-kiểm-thử-và-khoá-kết-quả)
12. [An toàn và quyền riêng tư](#12-an-toàn-và-quyền-riêng-tư)
13. [Hạn chế, nói thẳng](#13-hạn-chế-nói-thẳng)
14. [Bản đồ tài liệu](#14-bản-đồ-tài-liệu)
15. [Giấy phép và dữ liệu](#15-giấy-phép-và-dữ-liệu)

---

## 1. Sản phẩm này là gì

Bảng điện cho bạn thấy **giá** và **khối lượng**. Nhưng ba câu hỏi quan trọng nhất của một người giao dịch cỡ lớn lại không nằm trên bảng điện:

| Bạn tự hỏi | Bảng điện trả lời được không? | Undercurrent trả lời bằng |
|---|---|---|
| "Khối ngoại mua ròng hôm nay là **gom thật** hay chỉ là nhiễu?" | Chỉ cho một con số cộng dồn | Mức bất thường theo từng phút, độ bền của dòng tiền, và giá có phản ứng hay chưa |
| "3 bước giá dày kia có phải **thanh khoản thật**?" | Chỉ cho thấy lệnh đang treo | Lệnh lớn có bị **rút** khi giá đến gần không, sổ lệnh hồi phục nhanh hay chậm sau khi bị quét |
| "Đặt **10 tỷ** thì trượt bao nhiêu, có vượt hạn mức không?" | Không | Chi phí ước lượng theo khoảng, thời gian thực thi, và cổng hạn mức PASS / WARN / REJECT kèm lý do |

Tên **Mạch Ngầm** (Undercurrent) đến từ đây: cả ba thứ đều là dòng chảy *bên dưới mặt nước*, không hiện lên bảng giá.

**Dành cho ai.** Chuyên viên phân tích và trader của quỹ nhỏ, môi giới khách hàng tổ chức, nhà đầu tư cá nhân vốn lớn (khoảng 1 đến 10 tỷ đồng một lệnh trở lên). Người dùng phụ: bộ phận quản trị rủi ro (hạn mức, độ tập trung, số ngày thanh khoản) và người nghiên cứu vi cấu trúc thị trường.

**Không phải là gì.** Không phải tín hiệu mua/bán. Không dự báo giá. Không đặt lệnh thật. Không phải bằng chứng thao túng: các cờ cảnh báo là *dấu hiệu* và luôn kèm số liệu, ngưỡng, nguồn để người dùng tự đánh giá.

---

## 2. Điểm nhấn

| | Điểm nhấn | Vì sao quan trọng |
|---|---|---|
| 🔁 | **Phát lại tất định (deterministic replay)** | Cùng dữ liệu vào, cùng kết quả ra, từng byte. Engine chỉ đọc "đồng hồ sự kiện", không bao giờ đọc giờ hệ thống. Nhờ vậy kết quả kiểm chứng được và demo chạy được cả ngoài giờ giao dịch. |
| 🔒 | **Khoá băm theo từng phiên** | Kết quả mỗi phiên được băm (hash) và ghi vào file khoá. Công cụ `verify_locks` cho biết một thay đổi là do **dữ liệu đầu vào** đổi hay do **logic** đổi. Không ai âm thầm sửa số. |
| 🧮 | **Công thức là hợp đồng** | Mọi chỉ số có một mục trong `FORMULAS.md`, mọi ngưỡng nằm trong `configs/*.yaml`, mọi hàm trích dẫn mục công thức của nó. Không có "số ma thuật" trong mã. |
| 🕵️ | **Phát hiện thanh khoản ảo** | Tách lệnh *bị khớp* khỏi lệnh *bị huỷ*, phân biệt *dời giá* (REPRICE) với *rút lệnh* (PULL), loại nhiễu do bản sao sổ lệnh nhấp nháy. |
| 🧭 | **Khai báo giới hạn ngay cạnh kết quả** | Cờ chất lượng (`WARMUP_SAME_SESSION`, `STALE_BOOK_ASOF`, `FLAT_PROFILE`, …) hiện cùng con số. Thiếu dữ liệu thì báo "không có dữ liệu", không điền số 0. |
| 🛡️ | **An toàn theo thiết kế** | Không có client đặt lệnh trong mã nguồn, có test chặn mọi đường dẫn giao dịch của NEO. Bản công khai chỉ đọc, không chứa khoá nhà cung cấp. |
| 🧪 | **Kiểm thử nhiều tầng** | Công thức có fixture tính tay, thuộc tính bất biến bằng Hypothesis, bơm lỗi (mất kết nối, trùng, sai thứ tự, hết hạn token), e2e trình duyệt. |
| 🌐 | **Song ngữ, hai giao diện** | Tiếng Việt / tiếng Anh, sáng / tối; thuật ngữ tài chính chuẩn (OBI, VWAP, bps, ATO, ATC) giữ nguyên. |

---

## 3. Ba câu hỏi, ba module

### A. Foreign Flow Radar: khối ngoại có đang gom âm thầm?

Mỗi phút, với mỗi mã, hệ thống đo bốn thứ:

1. **Bất thường:** dòng ròng ngoại phút này lệch bao nhiêu so với "bình thường" (robust z-score, chịu được giá trị ngoại lai).
2. **Bền vững:** các phút lệch cùng hướng có cộng dồn được không (CUSUM). Một phút đột biến chưa phải gom hàng; mười phút liên tục mới là.
3. **Giá phản ứng chưa:** nếu ngoại mua mạnh mà giá gần như đứng yên, đó là **gom âm thầm** (STEALTH). Nếu giá đã chạy theo, là gom quyết liệt (AGGRESSIVE). Nếu giá đi ngược, là bị hấp thụ (ABSORPTION).
4. **Bối cảnh:** tỷ trọng ngoại trong thanh khoản, room còn lại, dòng ngoại trên hợp đồng tương lai.

Kết quả là một lớp phân loại (gom âm thầm, gom quyết liệt, phân phối, tín hiệu hai chiều, …) cùng cảnh báo có số liệu và lời giải thích.

### B. Book Integrity: sổ lệnh có bẫy thanh khoản?

Từ ảnh chụp sổ lệnh 3 mức giá, hệ thống đo spread theo tick, độ sâu theo VND, mất cân bằng OBI/WOBI và OFI. Điểm khác biệt là **tách hủy lệnh khỏi khớp lệnh**: khi độ sâu giảm, bao nhiêu phần là do khớp, bao nhiêu phần là do huỷ? Từ đó phát hiện:

- **PULL:** một "bức tường" lệnh lớn bị rút khi giá tiến lại gần.
- **REPRICE:** bức tường chỉ dời sang giá tích cực hơn (không phải rút).
- **SWEEP + resilience:** sổ bị quét, mất bao lâu để hồi phục quote tốt nhất.
- **THIN_BOOK** và cờ **LIQUIDITY_TRAP ("dấu hiệu thanh khoản ảo")** khi nhiều dấu hiệu cùng xuất hiện.

### C. Pre-trade Impact & Limit Gate: lệnh lớn tốn bao nhiêu?

Nhập mã, chiều, giá trị (ví dụ 10 tỷ). Nhận về trước khi đặt:

- Bao nhiêu khớp ngay trong 3 mức đang hiển thị, VWAP là bao nhiêu.
- Chi phí tổng (bps và VND) dưới dạng **khoảng** theo hệ số κ ∈ [0,5; 1,0].
- Thời gian cần nếu chỉ tham gia tối đa ρ% khối lượng thị trường.
- Có chạm trần/sàn không.
- Cổng hạn mức: từng kiểm tra PASS / WARN / REJECT kèm giá trị đo, ngưỡng và lý do.
- Có thể **mô phỏng khớp** trên dữ liệu phát lại và so dự báo với thực hiện (TCA).

### Module hỗ trợ

Kiểm tra chất lượng dữ liệu (DQ) · đối soát NEO với SSI · danh mục mô phỏng (NAV, tỷ trọng, HHI, số ngày thanh khoản, stress) · mô phỏng khớp lệnh và TCA · basis hợp đồng tương lai VN30F1M so với VN30.

---

## 4. Một vòng quanh sản phẩm

Giao diện chia thành bốn không gian làm việc (bản công khai ẩn không gian Vận hành):

| Không gian | Màn hình | Dùng để |
|---|---|---|
| **Giao dịch** (Front) | Tổng quan · Dòng ngoại · Toàn vẹn sổ lệnh · Trước giao dịch | Xem ba câu trả lời A, B, C của một phiên |
| **Hậu giao dịch** (Back) | Lệnh mô phỏng & TCA · Danh mục · Đánh giá batch | Theo dõi lệnh đã mô phỏng, danh mục, độ chính xác dự báo |
| **Rủi ro** (Risk) | Tổng quan rủi ro | Hạn mức, lệnh bị từ chối, A/B trên mã đang nắm giữ, tiền mặt và T+2 |
| **Vận hành** (Ops, chỉ bản cục bộ) | Chất lượng dữ liệu · Pipeline · Phương pháp & giới hạn | Kiểm tra dữ liệu và đọc phương pháp |

![Rủi ro](docs/img/risk.png)
![Hậu giao dịch](docs/img/post-trade.png)

Hướng dẫn từng bước cho từng màn hình: [`docs/USER_GUIDE.md`](docs/USER_GUIDE.md).

---

## 5. Bóc tách từng lớp

Hệ thống là một chuỗi lớp, mỗi lớp có **một trách nhiệm** và chỉ nói chuyện với lớp kề nó.

```text
 ┌─────────────────────────────────────────────────────────────────────────────┐
 │ L7  GIAO DIỆN       web/ (React, ECharts)  — chỉ hiển thị, không tự tính tiền │
 ├─────────────────────────────────────────────────────────────────────────────┤
 │ L6  API             FastAPI /v1  — chỉ đọc khi công khai; C tính theo yêu cầu │
 ├─────────────────────────────────────────────────────────────────────────────┤
 │ L5  LƯU TRỮ         PostgreSQL 16 + TimescaleDB (8 schema)                    │
 ├─────────────────────────────────────────────────────────────────────────────┤
 │ L4  PHÂN TÍCH       A (ngoại) · B (sổ lệnh) · C (pre-trade) · mô phỏng · TCA  │
 │                     · rủi ro danh mục · basis                                │
 ├─────────────────────────────────────────────────────────────────────────────┤
 │ L3  BAR & BASELINE  bar 15 giây / 1 phút · baseline theo khung giờ            │
 ├─────────────────────────────────────────────────────────────────────────────┤
 │ L2  CHUẨN HOÁ & DQ  giải mã · đơn vị · múi giờ · trùng · lệch thứ tự · cờ lỗi │
 ├─────────────────────────────────────────────────────────────────────────────┤
 │ L1  BRONZE          bản tin gốc nén zstd, chỉ ghi nối thêm, là bằng chứng     │
 ├─────────────────────────────────────────────────────────────────────────────┤
 │ L0  THU THẬP        collector trên EC2: NEO WebSocket/REST + SSI REST         │
 └─────────────────────────────────────────────────────────────────────────────┘
```

| Lớp | Trách nhiệm | Quy tắc cứng | Thư mục |
|---|---|---|---|
| **L0 Thu thập** | Nhận dữ liệu NEO (stream và REST) và SSI (lịch sử). Tự kết nối lại, làm mới token, giới hạn tần suất. | ≤ 4 yêu cầu/giây (NEO cho 5); không bao giờ gọi endpoint đặt lệnh. | `collector/`, `providers/` |
| **L1 Bronze** | Ghi nguyên văn bản tin, nén zstd, theo ngày và giờ. | Chỉ ghi nối thêm. Dữ liệu đã mất không thu lại được nên lớp này tách khỏi mọi thứ khác. | `bronze/` |
| **L2 Chuẩn hoá & DQ** | Đưa mọi thứ về cùng đơn vị (VND nguyên, cổ phiếu), cùng múi giờ; loại trùng, bản tin cũ, sổ lệnh chéo/khoá; ghi vấn đề vào `ops.dq_issue`. | Chuẩn hoá đơn vị **chỉ** làm ở mapper. | `normalize/`, `dq/`, `store/` |
| **L3 Bar & baseline** | Gom luồng không đều thành bar cách đều; tạo baseline "cùng khung giờ các phiên trước". | Một giá trị tại thời điểm t chỉ dùng dữ liệu ≤ t (không nhìn trước). | `bars/` |
| **L4 Phân tích** | Tính A, B, C, mô phỏng, TCA, rủi ro. | Mọi công thức khớp `FORMULAS.md`; ngưỡng đọc từ `configs/`. | `analytics/`, `execution/`, `risk/` |
| **L5 Lưu trữ** | Lưu bar, chỉ báo, cảnh báo, lệnh mô phỏng. | `timestamptz`; `session_date` theo `Asia/Ho_Chi_Minh`. | `store/`, `docs/schema.sql` |
| **L6 API** | Phục vụ dữ liệu; tính pre-trade khi có yêu cầu. | Bản công khai: chỉ đọc, giới hạn tần suất, không có khoá nhà cung cấp. | `api/` |
| **L7 Giao diện** | Hiển thị, không tự tính số liệu tài chính. | Chuỗi UI nằm trong catalog vi/en. | `web/` |

Xuyên suốt các lớp có hai "trục":

- **Trục thời gian:** *đồng hồ sự kiện* (engine không đọc giờ hệ thống) → phát lại tất định.
- **Trục niềm tin:** *khoá băm* và *cờ chất lượng* → biết số nào đáng tin và vì sao.

Chi tiết từng lớp, quyết định thiết kế (ADR) và mô hình triển khai: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

---

## 6. Luồng kỹ thuật vận hành

### 6.1 Từ bản tin đến cảnh báo

```text
        EC2 (Elastic IP đã đăng ký với NEO)
 NEO WS + REST ─► collector ─► bronze/<ngày>/NEO/<topic>-<giờ>.jsonl.zst
                                       │  chép về máy phát triển, đối chiếu số byte
                                       ▼
 SSI REST ─► ssi_backfill ─► bronze/<ngày>/SSI/…           (lịch sử ngày, tham chiếu)
                                       │
                    cycle:  ssi ─► ingest ─► engine    (chỉ chạy lại khi đầu vào đổi)
                                       │
   ingest : giải mã · chuẩn hoá · kiểm tra chất lượng · ghi snapshot
   engine : đồng hồ sự kiện ─► bar 15 s / 1 phút ─► module A, B ─► cảnh báo
                                                  └► mô phỏng khớp ─► TCA
                                       ▼
        PostgreSQL + TimescaleDB ─► FastAPI /v1 ─► Web
        (module C tính khi có yêu cầu)
```

### 6.2 Một cảnh báo ra đời như thế nào (module A)

```text
bản tin NEO (cộng dồn: khối lượng ngoại mua/bán, tổng GTGD)
   │  loại trùng / bản tin cũ (DQ)
   ▼
chuỗi tăng đơn điệu  C(t) = max đã thấy   ← một bản tin "tụt" không tạo dòng tiền âm
   │  chênh lệch theo từng bar 1 phút
   ▼
ΔNFV = (ΔKL ngoại mua − ΔKL ngoại bán) × VWAP của bar
   │  so với baseline cùng khung giờ  →  robust z  (zA)
   ▼
CUSUM (S⁺ / S⁻) cộng dồn zA đã cắt ±5     ← bền vững?
   │  S⁺ > h = 4 và áp đảo S⁻ ?
   ▼
giá phản ứng? (R_run so với σ_run) + tỷ trọng ngoại FShare
   │
   ▼
phân loại: STEALTH / AGGRESSIVE / ACCUMULATION / DISTRIBUTION / MIXED
   │  giữ ≥ 3 bar liên tiếp (hysteresis) + cooldown 10 phút
   ▼
cảnh báo kèm: giá trị, ngưỡng, bội số ngưỡng, cờ chất lượng, nguồn NEO
```

### 6.3 Một yêu cầu pre-trade (module C)

```text
POST /v1/pretrade {symbol, side, notional, as_of, ρ, limit?}
   1. chọn sổ lệnh "đã chấp nhận" mới nhất có thời gian ≤ as_of
   2. kiểm tra độ mới của dữ liệu (STALE_BOOK_ASOF, INDICATIVE_ONLY)
   3. Q = làm tròn xuống theo lô 100 của (giá trị / giá tham chiếu)
   4. đi qua 3 mức giá  →  Q_vis, VWAP_vis, % khớp ngay
   5. chi phí tác động căn bậc hai  →  khoảng [I_lo, I_hi] bps và VND
   6. lịch thực thi theo ρ và khối lượng kỳ vọng từng phút
   7. cổng hạn mức: 12 kiểm tra PASS/WARN/REJECT  →  kết quả tệ nhất
   8. ngữ cảnh toàn vẹn sổ lệnh (có PULL gần đây? → VISIBLE_DEPTH_UNRELIABLE)
   ◄── {Q, Q_vis, VWAP_vis, impact_bps:[lo,hi], cost_vnd, minutes|days, flags, checks, data_as_of}
```

### 6.4 Chế độ chạy

| Chế độ | Nguồn dữ liệu | Cần tài khoản NEO? | Dùng khi |
|---|---|---|---|
| **REPLAY** | Đọc lại bronze đã lưu, đúng thứ tự | Không | Demo, kiểm thử, khoá kết quả, người đọc repo |
| **LIVE** | NEO WebSocket thời gian thực | Có, và IP đã đăng ký | Thu thập trên EC2 |
| **PUBLIC_READONLY** | CSDL đã dựng sẵn từ các phiên đã khoá | Không | Bản demo công khai |

---

## 7. Logic tài chính

Phần này giải thích *vì sao* các con số có ý nghĩa. Bản đầy đủ, có ví dụ tính tay: [`docs/FINANCE_LOGIC.md`](docs/FINANCE_LOGIC.md). Đặc tả chính xác từng công thức: [`docs/FORMULAS.md`](docs/FORMULAS.md).

### 7.1 Nền móng: luật thị trường Việt Nam

| Nội dung | Quy tắc dùng trong hệ thống |
|---|---|
| Bước giá HOSE | < 10.000đ: 10đ · 10.000 đến dưới 50.000đ: 50đ · từ 50.000đ: 100đ |
| Lô giao dịch | 100 cổ phiếu |
| Biên độ giá | HOSE ±7%, HNX ±10%, UPCoM ±15% |
| Phiên HOSE | ATO 09:00–09:15 · khớp liên tục 09:15–11:30 · nghỉ trưa · 13:00–14:30 · ATC 14:30–14:45 · thoả thuận 14:45–15:00 |
| Thanh toán | T+2: cổ phiếu mua hôm nay chỉ bán được từ chiều T+2 |
| Thuế bán | 0,1% trên giá trị bán (phí môi giới cấu hình trong `configs/fees.yaml`, hiện là giá trị minh hoạ) |

Thống kê vi cấu trúc **loại bỏ** ATO, ATC, thoả thuận và nghỉ trưa, vì sổ lệnh khi đó là chỉ báo, không phải thanh khoản khớp liên tục.

### 7.2 Ba ý tưởng thống kê dùng đi dùng lại

- **Robust z-score:** đo "lệch bao nhiêu" bằng trung vị và MAD thay vì trung bình và độ lệch chuẩn, để vài phút đột biến không làm hỏng thước đo. Có *sàn thang đo* (50 triệu VND) để phút yên ắng không phóng đại z.
- **CUSUM:** cộng dồn các độ lệch nhỏ cùng chiều; chỉ báo động khi vượt ngưỡng `h = 4`. Bắt được dòng tiền *bền* mà một ngưỡng đơn lẻ bỏ sót.
- **Baseline theo khung giờ:** khối lượng trong ngày có hình chữ U (sôi động đầu và cuối phiên). So 9:20 với 9:20 của các phiên trước, không so với trung bình cả ngày.

### 7.3 Dòng tiền ngoại (A) trong một câu

`ΔNFV = (KL ngoại mua tăng thêm − KL ngoại bán tăng thêm) × VWAP của bar`, sau đó chuẩn hoá bằng robust z, cộng dồn bằng CUSUM, rồi đối chiếu với phản ứng của giá. Giá trị ngoại do NEO báo **không** được dùng vì dao động; hệ thống tự tính từ khối lượng (đơn điệu) nhân VWAP.

### 7.4 Thanh khoản ảo (B) trong một câu

Độ sâu giảm có thể do **khớp** (thật) hoặc do **huỷ** (có thể ảo). Hệ thống phân bổ khối lượng khớp vào từng mức giá trên một *sổ lệnh ảo*, phần còn lại là huỷ. Bức tường lớn (≥ phân vị 90) bị huỷ ≥ 80% khi giá đến gần, và không hồi phục trong vòng 1 giây, là một **PULL**. Từ 2 PULL cùng phía trong 5 phút cộng với tỷ lệ huỷ bất thường (zCR ≥ 3) bật cờ `LIQUIDITY_TRAP`.

### 7.5 Chi phí lệnh lớn (C) trong một câu

```text
I_bps(Q; κ) = 0,5 × spread_bps  +  κ × σ_ngày × √(Q / ADV20) × 10⁴        κ ∈ {0,5; 1,0}
```

Nửa spread là chi phí vượt qua chênh lệch mua-bán; phần căn bậc hai là tác động giá, tăng theo căn của tỷ lệ lệnh so với thanh khoản trung bình 20 phiên (luật căn bậc hai, Almgren và cộng sự 2005; Tóth và cộng sự 2011). κ không hiệu chỉnh trên dữ liệu riêng nên kết quả là một **khoảng**, không phải một điểm.

**Ví dụ minh hoạ (số giả định, không phải dữ liệu thật).** Mua 40.300 cổ phiếu (~10 tỷ ở giá ~248.000đ), spread 4 bps, σ ngày 2%, ADV20 = 400.000 cổ phiếu:

| κ | Tác động | Chi phí xấp xỉ |
|---|---|---|
| 0,5 | 2 + 0,5 × 0,02 × √0,10075 × 10⁴ ≈ **33,7 bps** | ≈ 33,7 triệu VND |
| 1,0 | 2 + 1,0 × 0,02 × √0,10075 × 10⁴ ≈ **65,5 bps** | ≈ 65,4 triệu VND |

Ở ρ = 10% và khối lượng phẳng ADV20/225 mỗi phút, cần khoảng 227 phút (≈ 3,8 giờ) để thực hiện hết.

### 7.6 Cổng hạn mức

Mười hai kiểm tra, mỗi kiểm tra trả PASS / WARN / REJECT và kết quả chung là kiểm tra **tệ nhất**:

| Nhóm | Kiểm tra | Cảnh báo / từ chối (mặc định) |
|---|---|---|
| Lệnh | Giá trị lệnh tối đa | 5 tỷ / 20 tỷ |
| Thanh khoản | Tỷ lệ so với ADV20 | 5% / 10% |
| Danh mục sau lệnh | Tỷ trọng một mã · HHI · Top 3 | 20% / 30% · 0,25 / 0,35 · 60% / 75% |
| Thanh khoản danh mục | Số ngày để thoát vị thế | 1 / 3 ngày |
| Luật thị trường | Giá trung bình dự kiến có vượt trần/sàn không · số lượng là bội của lô 100 | theo `market_rules.yaml` |
| Nguồn lực | Đủ tiền (mua) · đủ cổ phiếu bán được T+2 (bán) | |
| Tuân thủ | Mã bị hạn chế · tự khớp với lệnh đang chờ | |
| Dữ liệu | Chất lượng dữ liệu | thiếu → REJECT; cũ/chỉ báo → WARN |

Giá trị nằm trong `configs/limits.yaml`, không có trong mã.

### 7.7 Mô phỏng khớp và TCA

Lệnh mô phỏng chỉ là *taker*, khớp trên dữ liệu **tương lai** của phiên phát lại, mỗi khoảng thời gian tối đa ρ × khối lượng thị trường, và có **bộ chặn thanh khoản ảo**: thanh khoản vừa biến mất không có giao dịch thì không được khớp (`PHANTOM_REFUSED`). TCA (Perold 1988) tách chi phí thành: trễ quyết định → đến sàn, trượt khi khớp, phí, và cơ hội bỏ lỡ cho phần chưa khớp.

> ⚠ **Thiên lệch đã biết:** phát lại là *vòng hở* (lệnh mô phỏng không làm giá sau đó dịch chuyển), nên chi phí thực hiện thiên **thấp** so với dự báo căn bậc hai vốn đã bao gồm tác động vĩnh viễn. Mọi bảng độ chính xác phải ghi chú điều này.

### 7.8 Rủi ro danh mục

`NAV = tiền + Σ q·P`, `w = q·P / NAV`, `HHI = Σ w²`, `Top-K = tổng K tỷ trọng lớn nhất`; số ngày thanh khoản `LD = |q|·P / (ρ·ADV20)`; stress thị trường −5/−10/−15% qua beta ước lượng từ lịch sử SSI (≥ 60 cặp quan sát, ít hơn thì β = 1 kèm cờ); stress thanh khoản: spread ×2.

---

## 8. Bắt đầu nhanh

Có ba cách, từ dễ đến đầy đủ.

### Cách 1. Xem bản công khai (không cần cài gì)

Mở **https://undercurrent-roan.vercel.app**. Chỉ đọc, dữ liệu 10 phiên đã khoá (2026-11-16 đến 2026-11-30). Đọc [Hướng dẫn sử dụng](docs/USER_GUIDE.md) để biết nên xem gì.

### Cách 2. Chạy cục bộ bằng dữ liệu mẫu (REPLAY)

Yêu cầu: Docker, [uv](https://docs.astral.sh/uv/), Node.js 20+, `make`.

```bash
git clone <repo-url> && cd Undercurrent

cp .env.example .env              # điền giá trị cục bộ; KHÔNG commit .env
                                  # đặt UC_API_KEY khác rỗng nếu muốn thử huỷ lệnh mô phỏng
uv sync                           # cài thư viện Python
docker compose up -d db           # PostgreSQL + TimescaleDB
uv run alembic upgrade head       # tạo lược đồ cho CSDL mới

# phát lại lát dữ liệu mẫu (ghi vào CSDL: chỉ dùng trên CSDL mới)
make replay DATE=2026-11-16 BRONZE_ROOT=tests/fixtures/neo/bronze_slice_2026-11-16

make api                          # API tại http://127.0.0.1:8000
cd web && npm install && npm run dev    # giao diện tại http://localhost:5173
```

Chế độ REPLAY **không cần** tài khoản NEO hay SSI. Lát mẫu chỉ dài vài giây (~1,3 MB) nên đủ để chạy luồng, nhưng không đủ để sinh nhiều cảnh báo; nhiều chỉ số sẽ mang cờ khởi động (`WARMUP_*`). Muốn xem đầy đủ, dùng bản công khai.

Kiểm tra nhanh API đã chạy:

```bash
curl -s http://127.0.0.1:8000/v1/mode
curl -s http://127.0.0.1:8000/v1/sessions
```

### Cách 3. Chạy trên dữ liệu thật (LIVE, dành cho chủ dự án)

Cần tài khoản VPBankS NEO và IP đã đăng ký; chạy trên EC2. Người đọc repo **không cần** cách này. Xem [`infra/ec2/README.md`](infra/ec2/README.md) và [`docs/DEPLOY.md`](docs/DEPLOY.md).

### Các lệnh thường dùng

| Lệnh | Việc |
|---|---|
| `make api` / `make api-dev` | Chạy API / chạy API tự tải lại khi sửa `src/` |
| `make replay DATE=…` | Phát lại một phiên đã lưu |
| `make dq-report DATE=…` | Báo cáo chất lượng dữ liệu của một phiên |
| `make foreign-report DATE=…` · `make book-report DATE=…` | Báo cáo module A / B |
| `make book-inspect DATE=… EVENT_ID=…` | Soi một sự kiện sổ lệnh |
| `make pretrade DATE=… NOTIONAL=10000000000 SYMBOL=VIC` | Tính pre-trade bằng dòng lệnh |
| `make batch-eval DATES="…" N=100 SEED=42` | Đánh giá TCA hàng loạt |
| `make lint` · `make test` · `make check` | Kiểm tra mã |
| `make collector` · `make health` | Thu thập thời gian thực và kiểm tra sức khoẻ (chỉ EC2, cần `.env`) |

---

## 9. Cấu hình

Mọi tham số nằm trong `.env` (mẫu: [`.env.example`](.env.example), không chứa giá trị thật) và `configs/*.yaml`.

| Nhóm | Nội dung |
|---|---|
| Chế độ | `APP_MODE` (`REPLAY` hoặc `LIVE`), `REPLAY_DIR`, `REPLAY_SPEED` |
| CSDL | `DATABASE_URL`, `POSTGRES_*` |
| NEO / SSI | khoá và địa chỉ dịch vụ (chỉ chế độ LIVE hoặc backfill) |
| API | `UC_API_KEY` (cho thao tác huỷ lệnh mô phỏng cục bộ), `PUBLIC_READONLY` |
| Theo dõi lỗi | `SENTRY_DSN_*` (mặc định tắt) |

| File cấu hình | Nội dung |
|---|---|
| `configs/analytics.yaml` | Ngưỡng và cửa sổ của module A, B, basis |
| `configs/limits.yaml` | Hạn mức cổng pre-trade, ρ, κ |
| `configs/fees.yaml` | Phí môi giới và thuế bán |
| `configs/market_rules.yaml` | Bước giá, lô, biên độ, phiên, ngày nghỉ |
| `configs/universe.yaml` | Danh mục theo dõi (VN30, chỉ số, hợp đồng tương lai gần) |
| `configs/dq.yaml` | Ngưỡng kiểm tra chất lượng dữ liệu |
| `configs/portfolio_demo.yaml` | Danh mục mô phỏng hư cấu cho pre-trade |

Đổi ngưỡng trong YAML **không** đòi sửa mã. Nhưng với phiên đã khoá, đổi ngưỡng làm `config_hash` đổi, nên cần quy trình khoá lại (mục 11).

---

## 10. Cấu trúc thư mục

```text
src/undercurrent/
  collector/   thu NEO WS/REST, ghi bronze, kiểm tra sức khoẻ
  providers/   client NEO và SSI, ánh xạ trường và đơn vị
  normalize/   mô hình chuẩn, đơn vị, thời gian
  dq/          kiểm tra chất lượng dữ liệu, đối soát
  store/       đọc bronze, ghi Postgres, ingest
  sources/     nguồn sự kiện: ReplaySource, LiveSource
  bars/        bar 15 giây và 1 phút, baseline theo khung giờ
  market_rules/ bước giá, lô, biên độ, phiên giao dịch
  analytics/   module A (ngoại), B (sổ lệnh), cảnh báo
  execution/   pre-trade C, mô phỏng khớp, TCA, batch eval
  risk/        danh mục, tập trung, thanh khoản, stress
  engine/      điều phối replay/live, run_id
  cycle/       chạy tăng dần: ssi → ingest → engine
  api/         FastAPI /v1, chế độ chỉ đọc công khai
  ops/         vân tay đầu vào, trạng thái khoá
  common/      cấu hình, log, phiên bản logic từng module
web/           giao diện React + TypeScript
configs/       ngưỡng, hạn mức, phí, luật thị trường
docs/          tài liệu (xem mục 14), schema.sql, docs/locks/
infra/         unit systemd, script CSDL, Cloudflare Tunnel
scripts/       verify_locks, recon NEO↔SSI, công cụ một lần
tests/         unit, property, contract, golden, integration, faults, e2e
```

---

## 11. Kiểm thử và khoá kết quả

```bash
make quick     # vòng lặp nhanh khi đang sửa (ruff, mypy, pytest chọn lọc, vitest)
make check     # cổng đầy đủ trước khi coi là xong: ruff, mypy, pytest song song, e2e khi đổi web/api, kiểm tra web
```

| Tầng | Kiểm cái gì |
|---|---|
| **Unit, fixture tính tay** | Công thức khớp con số tính bằng tay (ví dụ VIC 10 tỷ: Q = 40.300, Q_vis = 7.500, VWAP_vis = 248.289,33). |
| **Thuộc tính (Hypothesis)** | Bất biến: OBI ∈ [−1, 1], chi phí không giảm khi tăng khối lượng. |
| **Hợp đồng và golden** | Hình dạng API và đầu ra chuẩn không đổi ngoài ý muốn. |
| **Bơm lỗi (`tests/faults`)** | Mất kết nối NEO, SSI viết lại lịch sử giá, trùng, sai thứ tự, làm mới token. |
| **An toàn** | `tests/test_no_trading.py` chặn mọi đường dẫn đặt lệnh trong `src/`. Test chặn API nạp client nhà cung cấp. |
| **e2e trình duyệt** | Playwright chạy API riêng trên cổng trống. |
| **Bộ nhớ** | Dữ liệu xử lý theo luồng, hồi quy bộ nhớ có test. |

### Khoá băm: biết chắc số có bị đổi

Mỗi phiên đã khoá có các băm đầu ra (bar, chỉ số và cảnh báo A, sự kiện sổ lệnh và cảnh báo B) cùng khối `inputs` mô tả đầu vào. `scripts/verify_locks.py` chạy lại và phân loại từng sai lệch:

| Nhãn | Nghĩa | Hành động |
|---|---|---|
| `INPUTS_CHANGED[...]` | Dữ liệu đầu vào đã đổi | Khoá lại kèm khối `inputs` mới, **không** tăng phiên bản logic |
| `LOGIC_DRIFT` | Cùng đầu vào, kết quả khác | Tăng `MODULE_LOGIC` của module liên quan |
| `UNATTRIBUTED` | Không quy được nguyên nhân | Xử lý như đổi logic |

Mọi lần khoá lại cần báo cáo khác biệt theo ngày và được chủ dự án duyệt; không trộn đổi logic với đổi dữ liệu trong một lần khoá. Hiện tất cả phiên đã khoá khớp.

---

## 12. An toàn và quyền riêng tư

- **Không có đường đặt lệnh thật.** Mã nguồn không chứa client đặt lệnh; test quét `src/` để chắc chắn điều đó. Mọi lệnh là bản ghi mô phỏng (`is_simulated = TRUE`).
- **Không dùng endpoint tài khoản/tài sản.** Danh mục là mô phỏng.
- **Không có bí mật trong repo.** Khoá, token, số tài khoản, địa chỉ IP của máy chủ đều đọc từ môi trường; log và báo cáo lỗi được lọc.
- **Bản công khai:** chỉ đọc (mọi phương thức ghi bị 403, trừ `POST /v1/pretrade` chỉ tính toán), giới hạn tần suất theo IP, API từ chối khởi động nếu môi trường có khoá nhà cung cấp. Kiểm toán endpoint: [`docs/PUBLIC_API_AUDIT.md`](docs/PUBLIC_API_AUDIT.md).
- **Dữ liệu vận hành công khai** theo danh sách cho phép hẹp (trạng thái chạy, vấn đề DQ đã làm sạch, mã chạy).

---

## 13. Hạn chế, nói thẳng

Các kết quả là *dấu hiệu*, không phải bằng chứng. Những điều cần biết trước khi diễn giải:

- **Sổ lệnh chỉ có 3 mức**, dạng ảnh chụp: không thấy lệnh đơn lẻ, lệnh ẩn, hay lệnh bị rút ngoài cửa sổ hiển thị.
- **Số phiên còn ít** (10 phiên đã khoá), nên baseline và mọi thống kê đều mẫu nhỏ.
- **Module A hiện so với lịch sử trong cùng phiên**, chưa so với cùng khung giờ các phiên trước; mọi cảnh báo A mang cờ `WARMUP_SAME_SESSION`. Đây là việc tiếp theo.
- **κ lấy từ tài liệu**, chưa hiệu chỉnh trên dữ liệu thực hiện của hệ thống.
- **Mô phỏng khớp là taker, vòng hở**: không có vị trí trong hàng đợi, không có phản ứng của thị trường với lệnh của ta, nên TCA thiên thấp.
- **Phí môi giới là giá trị minh hoạ**, cần thay bằng biểu phí công bố trước khi dùng thật.
- **Lịch thực thi** đang dùng khối lượng phẳng ADV20/225 thay vì hình chữ U thật.

Danh sách đầy đủ, kèm lý do và hướng khắc phục: [`docs/LIMITATIONS.md`](docs/LIMITATIONS.md).

---

## 14. Bản đồ tài liệu

Mỗi tài liệu có bản tiếng Việt (`*.md`) và tiếng Anh (`*.en.md`), trừ khi ghi chú khác. Chỉ mục: [`docs/README.md`](docs/README.md).

| Bạn muốn | Đọc |
|---|---|
| **Dùng** sản phẩm | [`docs/USER_GUIDE.md`](docs/USER_GUIDE.md) |
| Hiểu **hệ thống được thiết kế** thế nào | [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) |
| Hiểu **logic tài chính** bằng lời thường | [`docs/FINANCE_LOGIC.md`](docs/FINANCE_LOGIC.md) |
| Tra **công thức chính xác** | [`docs/FORMULAS.md`](docs/FORMULAS.md) (tiếng Anh, nguồn sự thật) |
| Biết **hạn chế** | [`docs/LIMITATIONS.md`](docs/LIMITATIONS.md) |
| Tra **bảng dữ liệu** | [`docs/DATA_DICTIONARY.md`](docs/DATA_DICTIONARY.md) · [`docs/schema.sql`](docs/schema.sql) |
| Tra **trường và đơn vị của NEO/SSI** | [`docs/NEO_FIELDS.md`](docs/NEO_FIELDS.md) |
| **Triển khai** | [`docs/DEPLOY.md`](docs/DEPLOY.md) · [`infra/ec2/README.md`](infra/ec2/README.md) |
| Kiểm toán **API công khai** | [`docs/PUBLIC_API_AUDIT.md`](docs/PUBLIC_API_AUDIT.md) |
| Theo dõi lỗi | [`docs/OBSERVABILITY.md`](docs/OBSERVABILITY.md) |
| Quy ước giao diện | [`docs/DESIGN.md`](docs/DESIGN.md) |
| Kế hoạch và phạm vi gốc | [`docs/PLAN.md`](docs/PLAN.md) · việc tồn: [`docs/BACKLOG.md`](docs/BACKLOG.md) |

---

## 15. Giấy phép và dữ liệu

Mã nguồn thuộc về tác giả. Dữ liệu thị trường thuộc về nhà cung cấp (VPBankS, SSI) và **không** được phân phối lại trong repo, ngoài các mẫu nhỏ trong `tests/fixtures/`. Trước khi chia sẻ rộng bản công khai, hãy kiểm tra điều khoản phân phối lại của hai nhà cung cấp.

<div align="center">

*Công cụ phân tích học thuật, không phải khuyến nghị đầu tư.*

</div>
