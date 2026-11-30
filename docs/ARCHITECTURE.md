# Kiến trúc Undercurrent (Mạch Ngầm)

Công thức: [`FORMULAS.md`](FORMULAS.md) · lược đồ CSDL: [`schema.sql`](schema.sql) ·
hạn chế: [`LIMITATIONS.md`](LIMITATIONS.md) · triển khai: [`DEPLOY.md`](DEPLOY.md).

## 1. Định vị

> Bảng điện cho bạn **thấy giá**. Undercurrent cho bạn thấy **cái chạy bên dưới giá**: dòng
> tiền ngoại đang gom âm thầm, thanh khoản ảo trong sổ lệnh, và cái giá phải trả cho một
> lệnh lớn trước khi bạn đặt nó.

Đây là công cụ phân tích học thuật, không phải khuyến nghị đầu tư. Hệ thống không đặt lệnh
thật và không dự báo giá.

## 2. Vấn đề và người dùng

| | |
|---|---|
| **Vấn đề** | Bảng điện chủ yếu hiển thị giá và khối lượng. Người dùng tự suy luận: khối ngoại mua ròng là gom thật hay nhiễu? Ba bước giá dày có phải thanh khoản thật? Lệnh 10 tỷ trượt bao nhiêu, có vượt hạn mức không? |
| **Người dùng chính** | Phân tích viên hoặc trader của quỹ nhỏ, môi giới khách hàng tổ chức, nhà đầu tư cá nhân vốn lớn (khoảng 1–10 tỷ đồng một lệnh trở lên). |
| **Người dùng phụ** | Quản trị rủi ro (hạn mức, độ tập trung, số ngày thanh khoản); người nghiên cứu vi cấu trúc. |
| **Giá trị** | Ba câu trả lời có số liệu và lời giải thích (mục 4). |

## 3. Phạm vi

| Nhóm | Nội dung |
|---|---|
| Lõi | **A. Foreign Flow Radar** (dòng tiền ngoại); **B. Book Integrity** (độ tin cậy của sổ lệnh); **C. Pre-trade Impact & Limit Gate** (chi phí và hạn mức trước giao dịch) |
| Hỗ trợ | Kiểm tra chất lượng dữ liệu; mô phỏng khớp lệnh và TCA; danh mục mô phỏng (NAV, tỷ trọng, HHI, số ngày thanh khoản, stress); trạng thái kết nối và độ mới của dữ liệu |
| Mở rộng | Basis VN30F1M so với VN30 |
| Chưa có | Đối soát tự động NEO với SSI (lược đồ có loại `RECON_MISMATCH`, mã chưa sinh loại này) |
| Không làm | VPIN, GARCH trong ngày, ML phát hiện bất thường, đăng nhập nhiều người dùng, Redis, Kafka, đặt lệnh thật |

## 4. Ba câu hỏi

**A. Khối ngoại có đang gom âm thầm?** Với mỗi mã và mỗi phút: dòng ròng ngoại bất thường
đến mức nào (robust z), tích luỹ có bền không (CUSUM), và giá có chạy tương xứng không.
Cảnh báo kèm số liệu, ngưỡng, tín hiệu xác nhận, cờ chất lượng và nguồn.
*Hiện trạng:* đặc tả cho phép so với cùng khung giờ của các phiên trước; engine hiện chưa
truyền mẫu của phiên trước vào module A, nên baseline là cửa sổ mở rộng **trong cùng
phiên** (cờ `WARMUP_SAME_SESSION`).

**B. Sổ lệnh có bẫy thanh khoản?** Đo spread theo tick, độ sâu theo VND, OBI/WOBI, OFI,
lượng đặt biến mất không do khớp, lệnh lớn bị rút khi giá đến gần (pull), thời gian độ sâu
hồi phục sau khi bị quét. Cờ `LIQUIDITY_TRAP` bật khi các dấu hiệu cùng xuất hiện. Đây là
dấu hiệu, không phải bằng chứng thao túng; dữ liệu 3 mức giá không cho thấy lệnh đơn lẻ.

**C. Lệnh lớn tốn bao nhiêu?** Nhập mã, chiều, giá trị hoặc khối lượng. Kết quả: phần khớp
ngay được trong 3 mức hiển thị và VWAP; khoảng chi phí (bps và VND) theo hệ số
κ ∈ [0,5; 1,0]; thời gian cần nếu giữ tỷ lệ tham gia; kiểm tra trần/sàn; PASS/WARN/REJECT
cho từng hạn mức kèm lý do. Có thể mô phỏng khớp trên dữ liệu phát lại rồi so dự báo với
thực hiện (TCA).
*Hiện trạng:* lịch thực thi đang dùng profile khối lượng phẳng ADV20/225.

## 5. Kiến trúc

### 5.1 Luồng dữ liệu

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

Engine xử lý từng phiên đã lưu (`REPLAY`). Trong mã có hai nguồn sự kiện, `ReplaySource` và
`LiveSource` (đọc nối đuôi file bronze trên cùng máy), có test so khớp hai nguồn; CLI engine
hiện đọc qua bộ đọc bronze hoặc cache sự kiện, chưa nối `LiveSource`.

### 5.2 Bản công khai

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

- Engine **không** chạy trên EC2. CSDL công khai là bản dump từ máy phát triển, chỉ gồm các
  ngày có trong file khoá, và một phần dữ liệu vận hành theo danh sách cho phép.
- Ngoài SSH từ một địa chỉ cố định, EC2 không mở cổng vào; API và CSDL chỉ nghe trên
  `127.0.0.1`.
- Sau mỗi lần khoá lại, CSDL công khai và file khoá phải được cập nhật cùng nhau.
- Quy trình và ngân sách tài nguyên: [`DEPLOY.md`](DEPLOY.md).

### 5.3 Chế độ `PUBLIC_READONLY`

| Lớp | Hành vi |
|---|---|
| Phương thức | Mọi phương thức ghi bị trả 403 trước khi định tuyến. Ngoại lệ duy nhất: `POST /v1/pretrade` (chỉ tính toán, thân tối đa 16 KB). |
| Route | Chỉ route nằm trong danh sách cho phép được phục vụ; route khác trả 404, gồm route vận hành, `/docs`, `/openapi.json`. |
| Tải | Giới hạn theo IP: đọc 600/phút, tính toán 30/phút; mỗi lúc một phép tính; số lượt đọc đồng thời thấp hơn kích thước pool CSDL. |
| Cache | Chỉ phản hồi GET thành công, có dữ liệu, của ngày đã khoá và trước hôm nay mới được cache (kèm `ETag`); còn lại `no-store`. |
| Khởi động | API từ chối chạy nếu môi trường chứa khoá nhà cung cấp hoặc CORS là `*`. |
| Web | Ẩn không gian Vận hành và nút mô phỏng lệnh. |

Danh sách endpoint: [`PUBLIC_API_AUDIT.md`](PUBLIC_API_AUDIT.md).

### 5.4 Khoá kết quả (`docs/locks/`)

`hashes_lock.json` ghi cho từng ngày đã khoá:

| Thành phần | Nội dung |
|---|---|
| Băm đầu ra | bar; metric và cảnh báo module A; sự kiện sổ lệnh, metric và cảnh báo module B |
| `inputs` | `config_hash`, vân tay bronze NEO, cửa sổ ADV20/σ từ lịch sử SSI, trạng thái sổ cái mô phỏng |
| `provenance` | `run_id`, có dùng lại bar không, module đã chạy, `hash_scheme` |
| Toàn cục | phiên bản logic từng module, băm TCA của các lệnh mô phỏng được khoá |

`scripts/verify_locks.py` so kết quả hiện tại với file khoá và phân loại mỗi sai lệch:

| Nhãn | Ý nghĩa |
|---|---|
| `INPUTS_CHANGED[...]` | đầu vào đã đổi |
| `LOGIC_DRIFT` | cùng đầu vào nhưng đầu ra khác |
| `UNATTRIBUTED` | mục khoá không có `inputs` để quy nguyên nhân |

Quy tắc: logic đổi thì tăng phiên bản module; mọi lần khoá lại cần báo cáo khác biệt theo
ngày và được chủ dự án duyệt; không sửa tay giá trị khoá; không trộn thay đổi logic với
thay đổi dữ liệu trong một lần khoá. Chỉ khoá từ lần chạy đầy đủ (mọi module, không dùng
lại bar). Lịch sử: [`locks/baseline.md`](locks/baseline.md).

Giới hạn hiện tại: công cụ chỉ so `inputs` khi có băm đầu ra lệch, nên đầu vào đổi mà đầu
ra giữ nguyên không được báo ([`BACKLOG.md`](BACKLOG.md), mục 10).

### 5.5 Mã nguồn

| Thư mục (`src/undercurrent/`) | Việc |
|---|---|
| `collector/`, `providers/` | Thu NEO, backfill SSI, ghi bronze; ánh xạ trường và đơn vị |
| `normalize/`, `store/`, `dq/` | Mô hình chuẩn, đọc bronze, ghi CSDL, kiểm tra chất lượng |
| `sources/`, `bars/`, `engine/`, `cycle/` | Nguồn sự kiện, dựng bar, điều phối module, chạy tăng dần |
| `market_rules/` | Bước giá, lô, biên độ, phiên giao dịch |
| `analytics/`, `execution/`, `risk/` | Module A và B; module C, mô phỏng, TCA; danh mục |
| `api/`, `ops/`, `common/` | API, vân tay đầu vào và trạng thái khoá, tiện ích chung |

Web (`web/`) gồm các không gian Giao dịch, Hậu giao dịch, Rủi ro; bản chạy cục bộ có thêm
Vận hành (chất lượng dữ liệu, pipeline, phương pháp). Web không tự tính số liệu tài chính.

## 6. Dữ liệu

**Danh mục theo dõi** ([`configs/universe.yaml`](../configs/universe.yaml)): cổ phiếu VN30
(thành phần lấy từ nhà cung cấp, không viết cứng), chỉ số VNINDEX và VN30, hợp đồng tương
lai VN30 tháng gần nhất.

| Dữ liệu | Nguồn | Dùng cho |
|---|---|---|
| Sổ lệnh 3 mức, khớp lệnh | NEO (stream) | bar, B, C, mô phỏng |
| Khối ngoại (khối lượng, giá trị, room) | NEO | A |
| Chỉ số, phái sinh | NEO | bối cảnh, basis |
| Lịch sử ngày (giá, khối lượng, khối ngoại) | SSI (REST) | ADV20, σ ngày, stress |
| Danh mục | mô phỏng (cấu hình) | rủi ro, pre-trade |

- **Ba lớp:** bronze (bản tin gốc, chỉ ghi nối thêm) → chuẩn hoá và kiểm tra chất lượng →
  bar, chỉ báo, cảnh báo trong CSDL.
- **Lịch sử SSI bị viết lại** sau sự kiện doanh nghiệp: khi phát hiện, toàn bộ lịch sử của
  mã phải được tải lại và chỉ được áp dụng khi đầy đủ, nhất quán
  (`CORPORATE_ACTION_REBASE`).
- Trường và đơn vị: [`NEO_FIELDS.md`](NEO_FIELDS.md); từ điển:
  [`DATA_DICTIONARY.md`](DATA_DICTIONARY.md).
- Dữ liệu thị trường thuộc về nhà cung cấp và không nằm trong repo, trừ các mẫu nhỏ trong
  `tests/fixtures/`.

## 7. Quyết định thiết kế (ADR tóm tắt)

| # | Quyết định | Lý do và hệ quả |
|---|---|---|
| ADR-1 | Bronze là file JSONL nén zstd; không lưu bản tin gốc trong Postgres | Bronze là bằng chứng và nguồn phát lại; file rẻ, chỉ ghi nối thêm, dễ cắt lát |
| ADR-2 | Một tiến trình engine cho chuẩn hoá và phân tích; không Redis | Quy mô vài chục mã không cần hàng đợi riêng; ít thành phần, dễ tái lập |
| ADR-3 | Engine chỉ biết thời gian sự kiện, nhận dữ liệu qua giao diện `Source` | Phát lại tất định nên kiểm thử và khoá được kết quả, chạy được ngoài giờ giao dịch |
| ADR-4 | Lưu `timestamptz`; `session_date` và hiển thị theo `Asia/Ho_Chi_Minh` | Không mơ hồ về múi giờ |
| ADR-5 | Giá chuẩn hoá về VND (`NUMERIC(18,2)`), khối lượng `BIGINT`, tiền dùng `Decimal` | Tránh nhầm nghìn đồng với đồng giữa hai nguồn |
| ADR-6 | NEO là nguồn cho mọi chỉ báo, cảnh báo và rủi ro trong phiên; SSI chỉ cho lịch sử và dữ liệu tham chiếu | Một nguồn rõ ràng; thiếu NEO thì báo thiếu, không lặng lẽ thay bằng SSI |
| ADR-7 | Mã nguồn không có client đặt lệnh; có test chặn đường dẫn giao dịch | Công cụ chỉ đọc; mọi lệnh đều là mô phỏng |
| ADR-8 | Gom dữ liệu thành bar 15 giây và 1 phút trước mọi thống kê trượt | Dữ liệu stream không cách đều |
| ADR-9 | Baseline theo khung giờ trong phiên | Thanh khoản có mùa vụ trong ngày; hiện trạng module A ở mục 4 |
| ADR-10 | Collector tách khỏi engine, chạy liên tục trên EC2 | Dữ liệu đã mất không thu lại được; engine sửa và phát lại sau |
| ADR-11 | Khoá băm theo ngày, kèm vân tay đầu vào | Phân biệt thay đổi do dữ liệu với do logic (mục 5.4) |
| ADR-12 | Công khai bằng CSDL dump chỉ đọc sau Cloudflare Tunnel, web trên Vercel | Không mở cổng vào, không chạy engine trên máy nhỏ, collector được ưu tiên |
