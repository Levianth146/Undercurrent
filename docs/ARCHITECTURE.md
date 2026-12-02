# Kiến trúc Undercurrent (Mạch Ngầm)

🇻🇳 Tiếng Việt · [🇬🇧 English](ARCHITECTURE.en.md)

Đọc kèm: [`FINANCE_LOGIC.md`](FINANCE_LOGIC.md) (logic tài chính) · [`FORMULAS.md`](FORMULAS.md) (công thức chính xác) · [`schema.sql`](schema.sql) (CSDL) · [`LIMITATIONS.md`](LIMITATIONS.md) (hạn chế) · [`DEPLOY.md`](DEPLOY.md) (triển khai).

**Tóm tắt một đoạn.** Undercurrent thu dữ liệu thị trường thô từ VPBankS NEO (chính) và SSI (bổ trợ), lưu nguyên văn làm bằng chứng, chuẩn hoá và kiểm tra chất lượng, dựng bar theo thời gian, rồi tính ba nhóm câu trả lời: dòng tiền ngoại (A), độ tin cậy của sổ lệnh (B), chi phí và hạn mức của lệnh lớn (C). Toàn bộ phần tính toán là *tất định*: cùng đầu vào cho cùng đầu ra, được khoá bằng băm. Hệ thống không bao giờ đặt lệnh thật.

---

## Mục lục

1. [Định vị, người dùng, phạm vi](#1-định-vị-người-dùng-phạm-vi)
2. [Nguyên tắc thiết kế](#2-nguyên-tắc-thiết-kế)
3. [Bối cảnh hệ thống](#3-bối-cảnh-hệ-thống)
4. [Các lớp và trách nhiệm](#4-các-lớp-và-trách-nhiệm)
5. [Luồng dữ liệu từ đầu đến cuối](#5-luồng-dữ-liệu-từ-đầu-đến-cuối)
6. [Thời gian, phát lại và tính tất định](#6-thời-gian-phát-lại-và-tính-tất-định)
7. [Mô hình dữ liệu](#7-mô-hình-dữ-liệu)
8. [Chất lượng dữ liệu](#8-chất-lượng-dữ-liệu)
9. [Ba module phân tích](#9-ba-module-phân-tích)
10. [Mô phỏng khớp lệnh, TCA, danh mục](#10-mô-phỏng-khớp-lệnh-tca-danh-mục)
11. [Khoá kết quả bằng băm](#11-khoá-kết-quả-bằng-băm)
12. [API và chế độ công khai chỉ đọc](#12-api-và-chế-độ-công-khai-chỉ-đọc)
13. [Triển khai](#13-triển-khai)
14. [Thuộc tính chất lượng và ngân sách tài nguyên](#14-thuộc-tính-chất-lượng-và-ngân-sách-tài-nguyên)
15. [Lỗi thường gặp và cách hệ thống phản ứng](#15-lỗi-thường-gặp-và-cách-hệ-thống-phản-ứng)
16. [Bản đồ mã nguồn](#16-bản-đồ-mã-nguồn)
17. [Quyết định thiết kế (ADR)](#17-quyết-định-thiết-kế-adr)

---

## 1. Định vị, người dùng, phạm vi

> Bảng điện cho bạn **thấy giá**. Undercurrent cho bạn thấy **cái chạy bên dưới giá**: dòng tiền ngoại đang gom âm thầm, thanh khoản ảo trong sổ lệnh, và cái giá phải trả cho một lệnh lớn trước khi bạn đặt nó.

Đây là công cụ phân tích học thuật, không phải khuyến nghị đầu tư. Hệ thống không đặt lệnh thật và không dự báo giá.

| | |
|---|---|
| **Vấn đề** | Bảng điện chủ yếu hiển thị giá và khối lượng. Người dùng tự suy luận: khối ngoại mua ròng là gom thật hay nhiễu? Ba bước giá dày có phải thanh khoản thật? Lệnh 10 tỷ trượt bao nhiêu, có vượt hạn mức không? |
| **Người dùng chính** | Phân tích viên hoặc trader của quỹ nhỏ, môi giới khách hàng tổ chức, nhà đầu tư cá nhân vốn lớn (khoảng 1 đến 10 tỷ đồng một lệnh trở lên). |
| **Người dùng phụ** | Quản trị rủi ro (hạn mức, độ tập trung, số ngày thanh khoản); người nghiên cứu vi cấu trúc. |
| **Giá trị** | Ba câu trả lời có số liệu, có lời giải thích, có thể kiểm chứng. |

| Nhóm | Nội dung |
|---|---|
| **Lõi** | **A. Foreign Flow Radar** (dòng tiền ngoại) · **B. Book Integrity** (độ tin cậy của sổ lệnh) · **C. Pre-trade Impact & Limit Gate** (chi phí và hạn mức trước giao dịch) |
| **Hỗ trợ** | Kiểm tra chất lượng dữ liệu; mô phỏng khớp lệnh và TCA; danh mục mô phỏng (NAV, tỷ trọng, HHI, số ngày thanh khoản, stress); trạng thái kết nối và độ mới của dữ liệu |
| **Mở rộng** | Basis VN30F1M so với VN30 |
| **Chưa có** | Đối soát NEO với SSI chạy tự động trong engine (lược đồ có loại `RECON_MISMATCH`; hiện đối soát chạy bằng `scripts/recon_neo_ssi.py`) |
| **Không làm** | VPIN, GARCH trong ngày, ML phát hiện bất thường, đăng nhập nhiều người dùng, Redis, Kafka, đặt lệnh thật |

---

## 2. Nguyên tắc thiết kế

Mỗi nguyên tắc dưới đây đi kèm *cơ chế* thực thi, không chỉ là mong muốn.

| # | Nguyên tắc | Cơ chế đảm bảo |
|---|---|---|
| P1 | **Chỉ đọc, không đặt lệnh thật** | Không có client đặt lệnh trong mã; `tests/test_no_trading.py` quét `src/` tìm đường dẫn giao dịch của NEO. Lệnh mô phỏng nằm riêng trong `exec.sim_order` với `is_simulated = TRUE`. |
| P2 | **NEO là nguồn duy nhất cho số liệu trong phiên** | SSI chỉ cấp lịch sử ngày, dữ liệu tham chiếu và đối soát. Thiếu NEO thì hiển thị "không có dữ liệu", không lặng lẽ thay bằng SSI. |
| P3 | **Tất định** | Engine chỉ đọc đồng hồ sự kiện; có test so khớp hai loại nguồn; kết quả được khoá bằng băm. |
| P4 | **Không nhìn trước (no look-ahead)** | Giá trị tại thời điểm t chỉ dùng dữ liệu có `exchange_ts ≤ t`; baseline chỉ dùng các phiên trước. |
| P5 | **Đơn vị và múi giờ không mơ hồ** | Giá là VND nguyên, khối lượng là cổ phiếu; đổi đơn vị chỉ ở mapper. Lưu `timestamptz`; `session_date` và hiển thị theo `Asia/Ho_Chi_Minh`. |
| P6 | **Thiếu dữ liệu thì nói thiếu** | Công thức trả `None` kèm cờ chất lượng, không bao giờ trả 0 hay chia cho ε. |
| P7 | **Ngưỡng là cấu hình, không phải mã** | Mọi ngưỡng ở `configs/*.yaml`; hàm trích dẫn mục `FORMULAS.md` của nó. |
| P8 | **Luôn có thể giải thích** | Mỗi cảnh báo và mỗi kiểm tra pre-trade nêu giá trị, ngưỡng, nguồn, thời điểm. |
| P9 | **Bộ nhớ có trần** | Dữ liệu một phiên xử lý theo luồng (lô ≤ 100.000 dòng); đỉnh RSS mục tiêu 1,5 GB mỗi tiến trình. |

---

## 3. Bối cảnh hệ thống

```text
                    ┌────────────────────┐   ┌────────────────────┐
                    │ VPBankS NEO (chính)│   │   SSI FastConnect  │
                    │ WebSocket + REST   │   │ REST (bổ trợ)      │
                    └─────────┬──────────┘   └─────────┬──────────┘
                              │ thời gian thực         │ lịch sử ngày, tham chiếu
                              ▼                        ▼
                    ┌─────────────────────────────────────────────┐
                    │            UNDERCURRENT (hệ thống này)       │
                    │ thu thập → bronze → chuẩn hoá/DQ → bar →     │
                    │ phân tích A/B/C → CSDL → API → web           │
                    └──────────────┬──────────────────────────────┘
                                   │ chỉ đọc
                                   ▼
                    Người dùng (phân tích viên, trader, quản trị rủi ro)

   Không có đường nào từ hệ thống tới: đặt lệnh, tài khoản, tài sản của NEO.
```

Hai điều cần nhớ:

- **Chỉ có hai nguồn dữ liệu ra bên ngoài**, và cả hai chỉ để *đọc*.
- **Người dùng không bao giờ chạm tới khoá nhà cung cấp.** Bản công khai chạy trên một tiến trình API không chứa khoá.

---

## 4. Các lớp và trách nhiệm

```text
 L7  Giao diện      web/                    hiển thị, không tự tính số liệu tài chính
 L6  API            api/                    phục vụ dữ liệu; tính pre-trade khi có yêu cầu
 L5  Lưu trữ        store/ + Postgres       bar, chỉ báo, cảnh báo, lệnh mô phỏng
 L4  Phân tích      analytics/ execution/ risk/
 L3  Bar, baseline  bars/                   gom luồng không đều thành lưới thời gian đều
 L2  Chuẩn hoá, DQ  normalize/ dq/          đơn vị, múi giờ, trùng, lệch thứ tự, cờ lỗi
 L1  Bronze         bronze/                 bản tin gốc, chỉ ghi nối thêm
 L0  Thu thập       collector/ providers/   NEO WS/REST, SSI REST
```

### L0 Thu thập (`collector/`, `providers/`)

- Nhận bản tin NEO qua WebSocket (nhị phân Avro, không phải JSON) và REST; nhận lịch sử ngày từ SSI.
- Tự kết nối lại; tự đăng nhập lại trước khi token hết hạn; coi im lặng quá `stream_stale_sec` trong phiên khớp là mất luồng và ép kết nối lại.
- Giới hạn tần suất bằng bộ rate-limiter chung, mặc định 4 yêu cầu/giây (NEO cho phép 5).
- Ưu tiên WebSocket hơn truy vấn định kỳ.
- Chạy liên tục trên EC2 có IP cố định đã đăng ký với NEO; tách khỏi engine vì **dữ liệu đã mất không thu lại được** còn engine thì sửa và chạy lại sau được.

### L1 Bronze (`bronze/`)

- Tệp JSONL nén zstd, đường dẫn `bronze/<ngày>/<NEO|SSI>/<topic>-<giờ>.jsonl.zst`.
- Ghi nối thêm, kèm số thứ tự cục bộ và sự kiện kết nối `_conn` (đứt/nối).
- Là **bằng chứng** và **nguồn phát lại**. Không lưu bản tin gốc vào Postgres: tệp rẻ hơn, dễ cắt lát, dễ đóng gói mẫu nhỏ.

### L2 Chuẩn hoá và DQ (`normalize/`, `dq/`, `store/`)

- Giải mã, ánh xạ trường nhà cung cấp sang mô hình chuẩn; đổi đơn vị về VND nguyên và cổ phiếu.
- Loại bản tin trùng (`DUPLICATE_SUPPRESSED`), bản tin cũ có khối lượng tụt lùi (`STALE_REGRESS`), sổ lệnh chéo/khoá (`CROSSED_OR_LOCKED_BOOK`), lệch bước giá (`OFF_TICK`), sổ lệnh nhấp nháy A→B→A (`STALE_BOOK`).
- Ghi vấn đề vào `ops.dq_issue`; ghi snapshot "đã chấp nhận" vào CSDL.

### L3 Bar và baseline (`bars/`)

- Gom luồng không đều thành bar **15 giây** và **1 phút** căn theo đồng hồ địa phương, chỉ trong các pha khớp liên tục.
- Tạo *baseline theo khung giờ*: giá trị cùng phút trong phiên của N phiên trước (xem [`FINANCE_LOGIC.md`](FINANCE_LOGIC.md)).
- Chuỗi bộ đếm cộng dồn được làm đơn điệu trước khi lấy chênh lệch (`bars-v2`).

### L4 Phân tích (`analytics/`, `execution/`, `risk/`)

- Module A, B, basis; module C; mô phỏng khớp; TCA; rủi ro danh mục.
- Hàm thuần cho thống kê (`analytics/stats.py`): trung vị, MAD, robust z, phân vị, CUSUM.
- Mọi ngưỡng đọc từ `configs/`.

### L5 Lưu trữ (`store/`, PostgreSQL 16 + TimescaleDB)

Tám schema: `ref`, `mkt`, `flow`, `deriv`, `analytics`, `exec`, `risk`, `ops` (xem [mục 7](#7-mô-hình-dữ-liệu)).

### L6 API (`api/`)

FastAPI, tiền tố `/v1`. Xem [mục 12](#12-api-và-chế-độ-công-khai-chỉ-đọc).

### L7 Giao diện (`web/`)

React 19, Vite, TypeScript, ECharts, AG Grid, TanStack Query. Hiển thị qua REST và truy vấn định kỳ (không có WebSocket tới trình duyệt). Không tự tính số liệu tài chính. Chuỗi giao diện nằm trong catalog `vi.json` / `en.json` có cùng khoá.

---

## 5. Luồng dữ liệu từ đầu đến cuối

### 5.1 Luồng chính

```text
        EC2 (Elastic IP đã đăng ký với NEO)
  NEO WebSocket + REST ──► collector ──► bronze/<ngày>/NEO/<topic>-<giờ>.jsonl.zst
                                             │
                                             │ chép về máy phát triển, đối chiếu số byte
                                             ▼
        Máy phát triển
  SSI REST ──► ssi_backfill ──► bronze/<ngày>/SSI/…
                                             │
                            cycle:  ssi ─► ingest ─► engine   (chỉ chạy lại khi đầu vào đổi)
                                             │
                    ingest: giải mã, chuẩn hoá, kiểm tra chất lượng, ghi snapshot
                    engine: đồng hồ sự kiện ─► bar 15 s và 1 phút ─► A, B ─► cảnh báo
                                                                   └─► mô phỏng khớp, TCA
                                             │
                                             ▼
                    PostgreSQL 16 + TimescaleDB  ──►  FastAPI /v1  ──►  Web
                    (ref, mkt, flow, deriv,           (C tính khi      (React, Vite,
                     analytics, exec, risk, ops)       có yêu cầu)      REST + polling)
```

Engine xử lý từng phiên đã lưu (`REPLAY`). Trong mã có hai nguồn sự kiện, `ReplaySource` và `LiveSource` (đọc nối đuôi tệp bronze trên cùng máy), có test so khớp hai nguồn; CLI engine hiện đọc qua bộ đọc bronze hoặc cache sự kiện, chưa nối `LiveSource`.

### 5.2 Vòng đời một bản tin

| Bước | Việc | Nếu lỗi |
|---|---|---|
| 1 | Collector nhận bản tin, đóng dấu `recv_ts`, ghi vào bronze | Mất kết nối → ghi sự kiện `_conn`, tự nối lại |
| 2 | Ingest giải mã và ánh xạ sang mô hình chuẩn | Bản tin hỏng → `MALFORMED`, bỏ qua và ghi vấn đề |
| 3 | DQ loại trùng, bản tin cũ, sổ lệnh vô lý | Ghi `dq_issue`; bản tin không vào luồng "đã chấp nhận" |
| 4 | Engine đọc theo thứ tự, đẩy đồng hồ sự kiện | Khoảng trống dữ liệu → bar gắn `FEED_GAP`/`NO_DATA`, không tạo số |
| 5 | Dựng bar, tính A và B, mô phỏng khớp | Baseline không đủ → `None` + cờ, cảnh báo bị hạ mức hoặc chặn |
| 6 | Ghi bar, chỉ báo, cảnh báo, kèm `run_id` và `config_hash` | Ghi lại một phiên thì thay nguyên phân vùng (idempotent) |
| 7 | API đọc; web hiển thị cùng cờ chất lượng | Thiếu dữ liệu → "Không có dữ liệu cho phiên này", không hiện 0 |

---

## 6. Thời gian, phát lại và tính tất định

**Đồng hồ sự kiện.** Engine không bao giờ gọi `datetime.now()`. Thời gian chỉ tiến theo `exchange_ts` của bản tin. Hệ quả:

- Phát lại cùng một phiên hai lần cho **cùng từng byte** kết quả.
- Chạy được ngoài giờ giao dịch và trên máy không có kết nối NEO.
- Nhịp độ phát lại tuỳ chỉnh (`--speed 0` chạy nhanh nhất, `1` thời gian thực, `10` gấp 10).

**Giao diện `Source`.** Engine chỉ biết một giao diện nguồn sự kiện, có hai cài đặt: `ReplaySource` (đọc bronze) và `LiveSource` (nối đuôi). Test khẳng định hai nguồn cho cùng chuỗi sự kiện.

**Thứ tự.** Bản tin được sắp xếp theo thời gian sự kiện và số thứ tự cục bộ; ghi vào CSDL là idempotent (thay phân vùng theo `session_date` + `config_hash`/`run_id`).

**Múi giờ.** Lưu `timestamptz` tuyệt đối; `session_date` và mọi hiển thị theo `Asia/Ho_Chi_Minh` (GMT+7).

---

## 7. Mô hình dữ liệu

| Schema | Nội dung | Bảng chính |
|---|---|---|
| `ref` | Dữ liệu tham chiếu | `instrument`, `provider_symbol`, `trading_calendar`, `daily_bar` (lịch sử ngày từ SSI) |
| `mkt` | Thị trường (snapshot) | `quote_snapshot` (sổ lệnh 3 mức, khớp), `index_snapshot` |
| `flow` | Dòng tiền | `foreign_snapshot` (khối ngoại cộng dồn) |
| `deriv` | Phái sinh | `future_snapshot` (VN30F, open interest) |
| `analytics` | Kết quả phân tích | `bar`, `metric`, `alert`, `book_event` (PULL/SWEEP/REPRICE) |
| `exec` | Lệnh mô phỏng | `sim_order`, `sim_fill` |
| `risk` | Danh mục mô phỏng | `portfolio`, `position`, `portfolio_snapshot` |
| `ops` | Vận hành | `dq_issue`, `conn_event`, `recon_result`, `engine_state`, `audit_log`, `stage_run` |

Quy ước: giá `NUMERIC(18,2)` VND, khối lượng `BIGINT`, tiền dùng `Decimal` trong Python (tránh nhầm nghìn đồng với đồng giữa hai nguồn). Từ điển cột: [`DATA_DICTIONARY.md`](DATA_DICTIONARY.md). Lược đồ: [`schema.sql`](schema.sql), quản lý bằng Alembic.

### Danh mục theo dõi

Theo [`configs/universe.yaml`](../configs/universe.yaml): cổ phiếu VN30 (thành phần lấy từ nhà cung cấp, không viết cứng), chỉ số VNINDEX và VN30, hợp đồng tương lai VN30 tháng gần nhất.

| Dữ liệu | Nguồn | Dùng cho |
|---|---|---|
| Sổ lệnh 3 mức, khớp lệnh | NEO (stream) | bar, B, C, mô phỏng |
| Khối ngoại (khối lượng, giá trị, room) | NEO | A |
| Chỉ số, phái sinh | NEO | bối cảnh, basis |
| Lịch sử ngày (giá, khối lượng, khối ngoại) | SSI (REST) | ADV20, σ ngày, stress |
| Danh mục | mô phỏng (cấu hình) | rủi ro, pre-trade |

**Lịch sử SSI bị viết lại** sau sự kiện doanh nghiệp (chia tách, cổ tức): khi phát hiện, toàn bộ lịch sử của mã phải được tải lại và chỉ được áp dụng khi đầy đủ, nhất quán (`CORPORATE_ACTION_REBASE`).

---

## 8. Chất lượng dữ liệu

DQ không phải một bước phụ mà là một *lớp* có kết quả hiển thị cho người dùng. Một số cờ quan trọng:

| Cờ / loại vấn đề | Nghĩa | Tác động |
|---|---|---|
| `DUPLICATE_SUPPRESSED` | Bản tin trùng hệt | Loại, đếm |
| `STALE_REGRESS` | Khối lượng cộng dồn tụt lùi (bản sao cũ) | Loại khỏi luồng chấp nhận |
| `STALE_BOOK` | Sổ lệnh nhấp nháy A→B→A trong 1 giây | Loại khỏi tính toán B |
| `CROSSED_OR_LOCKED_BOOK`, `OFF_TICK` | Sổ lệnh chéo/khoá; giá lệch bước | Bỏ khoảng đó |
| `CUM_RESET` | Bộ đếm cộng dồn thật sự bị reset | Bar tương ứng không có dòng tiền |
| `FEED_GAP`, `NO_DATA` | Luồng im lặng quá lâu | Không tạo số cho bar đó |
| `FOREIGN_SEED_LATE` | Giá trị ngoại đầu tiên xuất hiện muộn | Ghi nhận, không hạch toán |
| `CORPORATE_ACTION_REBASE` | SSI viết lại lịch sử giá | Tải lại toàn bộ rồi mới áp dụng |

Một mã im lặng 20 đến 40 giây trong khi luồng khoẻ là **bình thường** (NEO phát theo thay đổi); vì vậy pre-trade chỉ coi dữ liệu là cũ khi *cả luồng* im lặng, khi đứt kết nối, hoặc khi mã im lặng hơn 30 phút trong phiên khớp.

---

## 9. Ba module phân tích

Bản giải thích bằng lời thường kèm ví dụ: [`FINANCE_LOGIC.md`](FINANCE_LOGIC.md). Đặc tả chính xác: [`FORMULAS.md`](FORMULAS.md). Phần này chỉ tóm tắt *luồng*.

### A. Foreign Flow Radar

```text
bộ đếm cộng dồn NEO → chuỗi đơn điệu → ΔNFV mỗi bar 1 phút
 → robust z so với baseline → CUSUM (S⁺, S⁻) → áp đảo? → giá phản ứng?
 → phân loại → hysteresis 3 bar → cảnh báo + giải thích
```

*Hiện trạng:* đặc tả cho phép so với cùng khung giờ của các phiên trước; engine hiện chưa truyền mẫu của phiên trước vào module A, nên baseline là cửa sổ mở rộng **trong cùng phiên** (cờ `WARMUP_SAME_SESSION`).

### B. Book Integrity

```text
2 snapshot liên tiếp → hợp lệ? → phân bổ khối lượng khớp vào sổ lệnh ảo
 → phần giảm còn lại = huỷ → tường lớn? → REPRICE hay PULL? → xác nhận ở snapshot sau
 → ≥ 2 PULL + tỷ lệ huỷ bất thường trong 5 phút → LIQUIDITY_TRAP
```

Dữ liệu 3 mức giá không cho thấy lệnh đơn lẻ; đây là dấu hiệu, không phải bằng chứng thao túng.

### C. Pre-trade Impact & Limit Gate

```text
mã + chiều + giá trị → sổ lệnh chấp nhận mới nhất ≤ as_of → Q (lô 100)
 → đi qua 3 mức → tác động căn bậc hai [lo, hi] → lịch thực thi theo ρ
 → 12 kiểm tra hạn mức → PASS/WARN/REJECT (tệ nhất) → ngữ cảnh toàn vẹn sổ lệnh
```

*Hiện trạng:* lịch thực thi dùng profile khối lượng phẳng ADV20/225 khi chưa đủ 5 phiên trước.

### Basis (mở rộng)

`F − I` giữa VN30F1M và VN30, carry quy năm, phân vị theo vị trí trong vòng đời hợp đồng; cảnh báo `BASIS_EXTREME`.

---

## 10. Mô phỏng khớp lệnh, TCA, danh mục

- **Mô phỏng:** lệnh *taker*, chỉ trong pha khớp liên tục, tối đa ρ × khối lượng thị trường mỗi khoảng, đi qua sổ lệnh ảo dùng chung, có bộ chặn thanh khoản ảo (`PHANTOM_REFUSED`). Lệnh người dùng chỉ vào trạng thái WORKING nếu cổng hạn mức cho PASS hoặc WARN.
- **Dự trữ tiền/cổ phiếu:** mua giữ trước `Q × P̂_hi × (1 + phí)`; bán giữ trước cổ phiếu đã thanh toán; cổ phiếu mua chỉ bán được sau T+2.
- **TCA:** tách chi phí thành trễ quyết định, trượt đến sàn, phí, cơ hội bỏ lỡ; so với dự báo bằng MAE, độ lệch (bias), độ phủ khoảng. Phát lại là *vòng hở* nên TCA thiên thấp (xem [`LIMITATIONS.md`](LIMITATIONS.md)).
- **Danh mục:** NAV, tỷ trọng, HHI, Top-K, số ngày thanh khoản, stress thị trường (β từ lịch sử SSI) và stress thanh khoản (spread ×2).

---

## 11. Khoá kết quả bằng băm

Mục tiêu: **chứng minh một con số không đổi**, hoặc nếu đổi thì biết *vì sao*.

`docs/locks/hashes_lock.json` ghi cho từng ngày đã khoá:

| Thành phần | Nội dung |
|---|---|
| Băm đầu ra | bar; metric và cảnh báo module A; sự kiện sổ lệnh, metric và cảnh báo module B |
| `inputs` | `config_hash`, vân tay bronze NEO, cửa sổ ADV20/σ từ lịch sử SSI, trạng thái sổ cái mô phỏng |
| `provenance` | `run_id`, có dùng lại bar không, module đã chạy, `hash_scheme` |
| Toàn cục | phiên bản logic từng module (`MODULE_LOGIC_*`), băm TCA của các lệnh mô phỏng được khoá |

`scripts/verify_locks.py` chạy lại và phân loại sai lệch:

| Nhãn | Ý nghĩa | Xử lý |
|---|---|---|
| `INPUTS_CHANGED[...]` | Đầu vào đã đổi | Khoá lại kèm `inputs` mới; **không** tăng phiên bản logic |
| `LOGIC_DRIFT` | Cùng đầu vào nhưng đầu ra khác | Tăng phiên bản logic của module |
| `UNATTRIBUTED` | Mục khoá không có `inputs` để quy nguyên nhân | Xử lý như đổi logic |

Quy tắc: logic đổi thì tăng phiên bản module; mọi lần khoá lại cần báo cáo khác biệt theo ngày và được chủ dự án duyệt; không sửa tay giá trị khoá; không trộn thay đổi logic với thay đổi dữ liệu trong một lần khoá; chỉ khoá từ lần chạy đầy đủ (mọi module, không dùng lại bar). Lịch sử: [`locks/baseline.md`](locks/baseline.md).

*Giới hạn hiện tại:* công cụ chỉ so `inputs` khi có băm đầu ra lệch, nên đầu vào đổi mà đầu ra giữ nguyên không được báo ([`BACKLOG.md`](BACKLOG.md), mục 10).

`config_hash` của engine băm `analytics.yaml` và `market_rules.yaml` **không gồm** danh sách ngày nghỉ, để thêm ngày nghỉ tương lai không làm mất hiệu lực các phiên đã khoá.

---

## 12. API và chế độ công khai chỉ đọc

API là FastAPI, tiền tố `/v1`. Các nhóm route: phiên và lịch (`/sessions`, `/calendar`, `/context`), thị trường (`/market/...`), dòng ngoại (`/foreign/...`), sổ lệnh (`/book/...`, sự kiện, terrain, timeline), pre-trade (`/pretrade`, `/pretrade/context`, đường cong và bề mặt chi phí), lệnh mô phỏng và danh mục (`/sim/orders`, `/portfolio...`), rủi ro (`/risk/overview`), chất lượng dữ liệu (`/dq/{ngày}`), đánh giá batch, và trạng thái (`/health`, `/mode`).

### Chế độ `PUBLIC_READONLY`

| Lớp | Hành vi |
|---|---|
| Phương thức | Mọi phương thức ghi bị trả 403 trước khi định tuyến. Ngoại lệ duy nhất: `POST /v1/pretrade` (chỉ tính toán, thân tối đa 16 KB). |
| Route | Chỉ route nằm trong danh sách cho phép được phục vụ; route khác trả 404, gồm route vận hành, `/docs`, `/openapi.json`. |
| Tải | Giới hạn theo IP: đọc 600/phút, tính toán 30/phút; mỗi lúc một phép tính; số lượt đọc đồng thời thấp hơn kích thước pool CSDL. |
| Cache | Chỉ phản hồi GET thành công, có dữ liệu, của ngày đã khoá và trước hôm nay mới được cache (kèm `ETag`); còn lại `no-store`. |
| Khởi động | API từ chối chạy nếu môi trường chứa khoá nhà cung cấp hoặc CORS là `*`. |
| Web | Ẩn không gian Vận hành và nút mô phỏng lệnh. |

Kiểm toán từng endpoint: [`PUBLIC_API_AUDIT.md`](PUBLIC_API_AUDIT.md).

Ở chế độ cục bộ, thao tác huỷ lệnh mô phỏng cần khoá `UC_API_KEY`; proxy phát triển của Vite chèn khoá này vào header cho `/v1`. Không đặt khoá vào biến `VITE_*` (sẽ bị đóng gói vào mã chạy trên trình duyệt).

---

## 13. Triển khai

### 13.1 Chạy cục bộ

`docker compose up -d db` (Postgres + TimescaleDB), engine chạy `REPLAY`, `make api`, `npm run dev` trong `web/`.

### 13.2 Bản công khai

```text
trình duyệt ── Vercel (web tĩnh)
    └── HTTPS ── Cloudflare ══ Tunnel (EC2 chủ động kết nối ra) ══ cloudflared
                                                                      │ 127.0.0.1:8000
       EC2: collector NEO (được ưu tiên tài nguyên)       FastAPI, PUBLIC_READONLY=true
                                                                      │ 127.0.0.1:5432
                                                          Postgres + TimescaleDB (Docker)
                                                                      ▲
       máy phát triển: verify_locks đạt ─► dump các ngày đã khoá ─► restore vào CSDL mới
```

- Engine **không** chạy trên EC2. CSDL công khai là bản dump từ máy phát triển, chỉ gồm các ngày có trong tệp khoá, và một phần dữ liệu vận hành theo danh sách cho phép (trạng thái chạy, vấn đề DQ đã làm sạch, mã chạy).
- Ngoài SSH từ một địa chỉ cố định, EC2 không mở cổng vào; API và CSDL chỉ nghe trên `127.0.0.1`. Cloudflare Tunnel do EC2 chủ động kết nối ra; địa chỉ IP công khai của máy không nằm trong DNS hay tệp công bố.
- Sau mỗi lần khoá lại, CSDL công khai và tệp khoá phải được cập nhật cùng nhau.
- Quy trình và ngân sách tài nguyên: [`DEPLOY.md`](DEPLOY.md).

---

## 14. Thuộc tính chất lượng và ngân sách tài nguyên

| Thuộc tính | Cách đạt được | Bằng chứng |
|---|---|---|
| **Tái lập** | Đồng hồ sự kiện, nguồn đóng, ghi idempotent | Băm khoá theo ngày; `verify_locks` |
| **An toàn** | Không client đặt lệnh; API không nạp client nhà cung cấp; bản công khai không có khoá | `tests/test_no_trading.py`, test bao đóng import API |
| **Đúng** | Công thức có fixture tính tay; thuộc tính bất biến | `tests/unit`, `tests/property` |
| **Bền** | Tự nối lại, làm mới token, watchdog luồng im lặng | `tests/faults` |
| **Hiệu năng** | Xử lý theo luồng, lô ≤ 100.000 dòng; một phiên engine chạy hàng trăm giây | Đo lường trong báo cáo hiệu năng |
| **Bộ nhớ** | Đỉnh RSS mục tiêu 1,5 GB mỗi tiến trình; lệnh nặng chạy qua `scripts/heavy.sh` | Test hồi quy bộ nhớ |
| **Tải công khai** | Giới hạn tần suất, một phép tính tại một thời điểm, cache theo ngày đã khoá | `PUBLIC_API_AUDIT.md` |

Ngân sách tài nguyên của EC2 (đĩa, RAM, swap) nằm trong [`DEPLOY.md`](DEPLOY.md) mục 1.

---

## 15. Lỗi thường gặp và cách hệ thống phản ứng

| Sự cố | Hệ thống làm gì | Người dùng thấy gì |
|---|---|---|
| Mất kết nối NEO | Ghi `_conn`, tự nối lại; im lặng quá `2 × stream_stale_sec` thì ép nối lại | Bar tương ứng gắn `FEED_GAP`; pre-trade báo `STALE_BOOK_ASOF` |
| Token hết hạn | Đăng nhập lại trước khi hết hạn (kế hoạch: 15 phút trước hạn; NEO không có endpoint làm mới) | Không thấy |
| Bản tin trùng, sai thứ tự | DQ loại và đếm | Số liệu DQ trên màn hình Chất lượng dữ liệu |
| Bộ đếm cộng dồn tụt lùi | Chuỗi đơn điệu; chỉ coi là reset thật khi tụt đủ lâu (≥ 20 khung và ≥ 60 giây) | Không có dòng tiền âm giả |
| SSI viết lại lịch sử | Tải lại toàn bộ mã; chưa đủ thì không áp dụng | Chu trình hiện chưa "sạch" cho tới khi tải lại xong |
| Không có danh mục | Pre-trade vẫn tính tác động; các kiểm tra phụ thuộc danh mục REJECT (`PORTFOLIO_MISSING`) | Cờ rõ ràng |
| Thiếu ADV20 hoặc σ ngày | `DATA_MISSING` → kiểm tra dữ liệu REJECT | "Không có dữ liệu" |
| Quá tải bản công khai | 429 / 503 | Thông báo lỗi có mã, không treo |

---

## 16. Bản đồ mã nguồn

| Thư mục (`src/undercurrent/`) | Việc |
|---|---|
| `collector/`, `providers/` | Thu NEO, backfill SSI, ghi bronze; ánh xạ trường và đơn vị |
| `normalize/`, `store/`, `dq/` | Mô hình chuẩn, đọc bronze, ghi CSDL, kiểm tra chất lượng |
| `sources/`, `bars/`, `engine/`, `cycle/` | Nguồn sự kiện, dựng bar, điều phối module, chạy tăng dần |
| `market_rules/` | Bước giá, lô, biên độ, phiên giao dịch |
| `analytics/`, `execution/`, `risk/` | Module A và B; module C, mô phỏng, TCA; danh mục |
| `api/`, `ops/`, `common/` | API, vân tay đầu vào và trạng thái khoá, tiện ích chung |

Web (`web/`) gồm các không gian Giao dịch, Hậu giao dịch, Rủi ro; bản chạy cục bộ có thêm Vận hành (chất lượng dữ liệu, pipeline, phương pháp).

---

## 17. Quyết định thiết kế (ADR)

| # | Quyết định | Lý do và hệ quả |
|---|---|---|
| ADR-1 | Bronze là tệp JSONL nén zstd; không lưu bản tin gốc trong Postgres | Bronze là bằng chứng và nguồn phát lại; tệp rẻ, chỉ ghi nối thêm, dễ cắt lát |
| ADR-2 | Một tiến trình engine cho chuẩn hoá và phân tích; không Redis | Quy mô vài chục mã không cần hàng đợi riêng; ít thành phần, dễ tái lập |
| ADR-3 | Engine chỉ biết thời gian sự kiện, nhận dữ liệu qua giao diện `Source` | Phát lại tất định nên kiểm thử và khoá được kết quả, chạy được ngoài giờ giao dịch |
| ADR-4 | Lưu `timestamptz`; `session_date` và hiển thị theo `Asia/Ho_Chi_Minh` | Không mơ hồ về múi giờ |
| ADR-5 | Giá chuẩn hoá về VND (`NUMERIC(18,2)`), khối lượng `BIGINT`, tiền dùng `Decimal` | Tránh nhầm nghìn đồng với đồng giữa hai nguồn |
| ADR-6 | NEO là nguồn cho mọi chỉ báo, cảnh báo và rủi ro trong phiên; SSI chỉ cho lịch sử và dữ liệu tham chiếu | Một nguồn rõ ràng; thiếu NEO thì báo thiếu, không lặng lẽ thay bằng SSI |
| ADR-7 | Mã nguồn không có client đặt lệnh; có test chặn đường dẫn giao dịch | Công cụ chỉ đọc; mọi lệnh đều là mô phỏng |
| ADR-8 | Gom dữ liệu thành bar 15 giây và 1 phút trước mọi thống kê trượt | Dữ liệu stream không cách đều |
| ADR-9 | Baseline theo khung giờ trong phiên | Thanh khoản có mùa vụ trong ngày (hình chữ U); hiện trạng module A ở mục 9 |
| ADR-10 | Collector tách khỏi engine, chạy liên tục trên EC2 | Dữ liệu đã mất không thu lại được; engine sửa và phát lại sau |
| ADR-11 | Khoá băm theo ngày, kèm vân tay đầu vào | Phân biệt thay đổi do dữ liệu với do logic (mục 11) |
| ADR-12 | Công khai bằng CSDL dump chỉ đọc sau Cloudflare Tunnel, web trên Vercel | Không mở cổng vào, không chạy engine trên máy nhỏ, collector được ưu tiên |
