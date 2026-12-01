# Undercurrent (Mạch Ngầm)

**Nền tảng cấu trúc thị trường và rủi ro thực thi cho cổ phiếu Việt Nam.**
Các bảng điện cho bạn thấy *giá*. Undercurrent cho thấy thứ chạy *bên dưới giá*: dòng tiền ngoại đang gom âm thầm, thanh khoản ảo trong sổ lệnh, và chi phí thật của một lệnh lớn trước khi bạn đặt nó.

Demo công khai (chỉ đọc, dữ liệu 10 phiên): https://undercurrent-roan.vercel.app

![Giao dịch](docs/img/trade.png) ![Rủi ro](docs/img/risk.png)

> Đồ án cá nhân cuối kỳ, học phần *Gói phần mềm ứng dụng cho tài chính 1*, chủ đề "Thử thách đổi mới công nghệ tài chính với NEO API/SSI".
> Đây là công cụ phân tích học thuật, **không phải khuyến nghị đầu tư** và **không đặt lệnh thật**.

*English summary: Undercurrent is a read-only market-microstructure and pre-trade risk platform for Vietnamese equities, built on the VPBankS NEO API (live feed) and SSI (history and reconciliation). It answers three questions: is foreign money quietly accumulating, is the order book hiding a liquidity trap, and what will a large order really cost. All results are deterministic, replayable and hash-locked.*

---

## Ba câu hỏi sản phẩm trả lời

| | Câu hỏi | Cách trả lời |
|---|---|---|
| **A** | Khối ngoại có đang gom âm thầm? | Dòng ròng ngoại theo bar 1 phút so với baseline robust z (hiện tính trong cùng phiên; baseline theo khung giờ từ các phiên trước là việc tiếp theo, xem docs/LIMITATIONS.md), CUSUM cho độ bền, điều kiện "âm thầm" khi giá không chạy tương xứng. Mỗi cảnh báo có số liệu, ngưỡng và nguồn. |
| **B** | Sổ lệnh có bẫy thanh khoản? | Spread theo tick, độ sâu theo VND, OBI, lệnh bị rút (pull event), thời gian hồi phục sau khi bị quét. Cờ "dấu hiệu thanh khoản ảo" khi các dấu hiệu cùng xuất hiện. |
| **C** | Lệnh lớn (ví dụ 10 tỷ) tốn bao nhiêu? | Walk-the-book trên 3 mức, chi phí ước lượng theo căn bậc hai với khoảng κ, lịch thực thi theo tỷ lệ tham gia, cổng hạn mức PASS/WARN/REJECT kèm lý do. Có thể mô phỏng khớp lệnh và so sánh dự báo với thực hiện (TCA). |

Ngoài ba module lõi còn có: kiểm tra chất lượng dữ liệu và đối soát NEO với SSI, danh mục mô phỏng (NAV, tập trung, số ngày thanh khoản, stress), và phân tích basis hợp đồng tương lai VN30F1M.

## Kiến trúc

```text
NEO WebSocket/REST ─┐                      ┌──► Engine (replay hoặc live)
SSI REST (lịch sử) ─┼─► Collector ─► bronze ─┤      bars 1 phút → baseline → module A / B
                    │   (EC2, IP cố định)   │      pre-trade C → mô phỏng khớp + TCA
                    │                       └──► Postgres + TimescaleDB ─► FastAPI /v1 ─► Web (React + ECharts)
```

- **Collector** ghi dữ liệu thô nén zstd theo ngày và giờ (`bronze/`), có tự kết nối lại và làm mới token.
- **Engine** đọc lại bronze theo thứ tự, tạo bar, baseline và các chỉ báo. Cùng đầu vào cho cùng đầu ra (băm nội dung được khoá, xem mục Kiểm thử).
- **API** chỉ đọc khi chạy công khai (`PUBLIC_READONLY=true`): ghi bị chặn, giới hạn tần suất, cache theo phiên đã khoá.
- **Web** có ba không gian làm việc: Giao dịch, Hậu giao dịch, Rủi ro; giao diện sáng/tối, tiếng Việt/tiếng Anh.

Chi tiết: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Công nghệ

Python 3.12 (FastAPI, SQLAlchemy, Alembic, pydantic, pyarrow) · PostgreSQL 16 + TimescaleDB · React 19, Vite, TypeScript, ECharts, TanStack Query · pytest, Hypothesis, Vitest, Playwright · Sentry (theo dõi lỗi, đã lọc dữ liệu nhạy cảm) · triển khai: AWS EC2, Cloudflare Tunnel, Vercel.

## Chạy thử

Yêu cầu: Docker, [uv](https://docs.astral.sh/uv/), Node.js 20+.

```bash
cp .env.example .env          # điền giá trị cục bộ; KHÔNG commit .env
docker compose up -d db       # PostgreSQL + TimescaleDB
uv run alembic upgrade head   # tạo lược đồ cho CSDL mới
# chạy lại lát dữ liệu mẫu; lệnh này ghi vào CSDL, chỉ dùng trên CSDL mới
make replay DATE=2026-11-16 BRONZE_ROOT=tests/fixtures/neo/bronze_slice_2026-11-16
make api                      # API tại http://127.0.0.1:8000
cd web && npm install && npm run dev
```

Chế độ `REPLAY` không cần tài khoản NEO hay SSI. Chế độ `LIVE` cần tài khoản VPBankS NEO và IP đã đăng ký, nên người đọc không cần dùng.

## Cấu hình

Mọi tham số nằm trong `.env` (mẫu: [`.env.example`](.env.example), không chứa giá trị thật) và `configs/*.yaml`:

| Nhóm | Nội dung |
|---|---|
| Chế độ | `APP_MODE` (`REPLAY` hoặc `LIVE`), `REPLAY_DIR`, `REPLAY_SPEED` |
| CSDL | `DATABASE_URL`, `POSTGRES_*` |
| NEO / SSI | khoá và địa chỉ dịch vụ (chỉ chế độ LIVE hoặc backfill) |
| Ngưỡng nghiệp vụ | `configs/analytics.yaml`, `limits.yaml`, `fees.yaml`, `market_rules.yaml`, `universe.yaml` |

## Cấu trúc thư mục

```text
src/undercurrent/
  collector/   thu NEO WS/REST, ghi bronze, health
  providers/   client NEO và SSI
  normalize/   chuẩn hoá bản tin, đơn vị, thời gian
  dq/          kiểm tra chất lượng dữ liệu, đối soát
  bars/        bar 1 phút, baseline
  analytics/   module A (khối ngoại) và B (sổ lệnh)
  execution/   pre-trade C, mô phỏng khớp, TCA
  risk/        danh mục, tập trung, thanh khoản
  engine/      điều phối replay/live, run_id
  api/         FastAPI /v1
  store/       bronze reader, ghi Postgres
web/           giao diện React
configs/       ngưỡng, hạn mức, phí, luật thị trường
docs/          tài liệu
infra/         unit systemd, script CSDL, triển khai
tests/         unit, property, contract, golden, integration, e2e
```

## Dữ liệu

Dữ liệu thô đi qua ba lớp: **bronze** (bản tin gốc nén theo giờ) → **chuẩn hoá và DQ** → **bar và chỉ báo** trong Postgres. Từ điển dữ liệu: [`docs/DATA_DICTIONARY.md`](docs/DATA_DICTIONARY.md); trường và đơn vị của NEO: [`docs/NEO_FIELDS.md`](docs/NEO_FIELDS.md); lược đồ: [`docs/schema.sql`](docs/schema.sql).

Repo **không** kèm dữ liệu NEO/SSI đầy đủ (điều khoản phân phối lại). `tests/fixtures/neo/bronze_slice_2026-11-16/` chứa một lát dữ liệu mẫu đủ để chạy replay.

## Kiểm thử và khoá kết quả

```bash
make check        # ruff, mypy, pytest (unit, property, contract), Vitest, e2e khi có đổi web/api
```

- Công thức có fixture tính tay; thuộc tính (OBI trong [−1, 1], chi phí tăng theo khối lượng) kiểm bằng Hypothesis.
- **Khoá băm (`docs/locks/`)**: kết quả của từng phiên được băm; `scripts/verify_locks.py` so sánh và phân loại thay đổi là do đầu vào hay do logic. Hiện tất cả phiên đã khoá khớp.
- Bơm lỗi trong `tests/faults` (mất kết nối NEO, SSI viết lại lịch sử giá); trùng, sai thứ tự và làm mới token được kiểm bằng unit test. Đối soát NEO với SSI theo từng mã, từng phiên bằng `scripts/recon_neo_ssi.py`.

## An toàn

Không có client đặt lệnh trong mã nguồn; có test chặn mọi đường dẫn đặt lệnh của NEO. Bản công khai không đăng nhập, chỉ đọc, giới hạn tần suất. Không lưu khoá hay token trong repo.

## Hạn chế

Sổ lệnh chỉ có 3 mức (không thấy lệnh đơn lẻ hay lệnh ẩn); số phiên thu thập còn ít nên kết quả mang tính chỉ dẫn; hệ số tác động κ lấy từ tài liệu, chưa hiệu chỉnh trên dữ liệu thực hiện của chính hệ thống; mô phỏng khớp là lệnh taker, không có vị trí trong hàng đợi. Đầy đủ tại [`docs/LIMITATIONS.md`](docs/LIMITATIONS.md).

## Tài liệu

| | |
|---|---|
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Phạm vi, kiến trúc, quyết định thiết kế |
| [`docs/FORMULAS.md`](docs/FORMULAS.md) | Đặc tả công thức mọi module |
| [`docs/DEPLOY.md`](docs/DEPLOY.md) | Triển khai EC2, Cloudflare, Vercel |
| [`docs/OBSERVABILITY.md`](docs/OBSERVABILITY.md) | Theo dõi lỗi bằng Sentry |
| [`docs/DESIGN.md`](docs/DESIGN.md) | Quy ước giao diện |

## Giấy phép

Mã nguồn thuộc về tác giả. Dữ liệu thị trường thuộc về nhà cung cấp (VPBankS, SSI) và không được phân phối lại ở đây.


