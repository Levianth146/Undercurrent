# UNDERCURRENT (Mạch Ngầm) — Master Plan

> Vietnam Market Structure & Execution Risk Platform
> Đồ án cá nhân cuối kỳ — "Gói phần mềm ứng dụng cho tài chính 1" (261BFF401101/02)
> Phiên bản plan: v1.1 — 14/11/2026. Không ràng buộc lịch: tiến độ theo **phase + tiêu chí hoàn thành (exit criteria)**. Ưu tiên chất lượng, độ đúng và bằng chứng hơn tốc độ.

Tài liệu này là nguồn sự thật (source of truth) cho phạm vi, kiến trúc và lộ trình. Công thức nằm ở `docs/FORMULAS.md`, schema ở `docs/schema.sql`.

---

## 0. Một câu định vị

> Các app chứng khoán Việt Nam hiện nay cho bạn **thấy giá**. Undercurrent cho bạn thấy **cái chạy bên dưới giá**: dòng tiền ngoại đang gom âm thầm, thanh khoản ảo trong sổ lệnh, và cái giá thật phải trả khi đặt một lệnh lớn, trước khi bạn đặt nó.

Tên "Undercurrent / Mạch Ngầm": cả ba câu hỏi cốt lõi đều là thứ **không hiện trên bảng điện**: dòng tiền âm thầm, lệnh ảo bị rút, chi phí ẩn của lệnh lớn.

## 1. Vấn đề, người dùng, giá trị

| | |
|---|---|
| **Vấn đề** | Bảng điện (FireAnt, Simplize…) chỉ hiển thị lại giá/khối lượng. Người dùng phải tự suy luận: khối ngoại mua ròng là gom thật hay nhiễu? 3 bước giá dày có phải thanh khoản thật? Đặt lệnh 10 tỷ thì trượt bao nhiêu, có vi phạm hạn mức không? |
| **Người dùng chính** | Chuyên viên phân tích / trader của quỹ nhỏ, môi giới khách hàng tổ chức, nhà đầu tư cá nhân vốn lớn (giao dịch ≥ 1–10 tỷ/lệnh). |
| **Người dùng phụ** | Bộ phận quản trị rủi ro (limit, concentration, liquidity days), nhà nghiên cứu vi cấu trúc (bộ dữ liệu nội ngày đã chuẩn hóa). |
| **Giá trị** | 3 câu trả lời có định lượng, có giải thích, có kiểm chứng (xem §3). |
| **Không phải** | Không phải khuyến nghị mua/bán. Không đặt lệnh thật. Không dự báo giá. |

## 2. Phạm vi đã chốt

| Mức | Module | Ghi chú |
|---|---|---|
| **Hero (làm sâu)** | A. Foreign Flow Radar — "khối ngoại có đang gom âm thầm?" | ΔNFV theo bar 1 phút, baseline cùng khung giờ, robust z, CUSUM, điều kiện "âm thầm" |
| | B. Book Integrity — "sổ lệnh có bẫy thanh khoản?" | spread theo tick, depth VND, OBI/WOBI, OFI, **phantom liquidity / pull events**, resilience |
| | C. Pre-trade Impact & Limit Gate — "mua 10 tỷ trượt bao nhiêu, vi phạm gì?" | walk-the-book L1–L3 + square-root impact (khoảng κ), lịch thực thi theo participation, limit gate PASS/WARN/REJECT |
| **Giữ, làm gọn** | Data quality + reconciliation NEO↔SSI | dedup, gap, stale, unit, out-of-order, conflict theo bar 1m + cuối phiên |
| | Simulated execution + TCA | fill theo participation trên snapshot tương lai (replay), so ước lượng vs thực hiện |
| | Portfolio mô phỏng | NAV, weights, HHI, top-k, liquidity days, stress (beta từ lịch sử SSI) |
| | Health / connection panel | trạng thái kết nối, độ trễ, last update GMT+7, mode LIVE/REPLAY |
| **Mở rộng (trong phạm vi)** | Basis VN30F1M − VN30 | basis, basis bps, carry năm hóa, percentile, alert (Phase 5) |
| **Nâng cao (Phase 7, sau khi lõi đạt DoD)** | Hiệu chỉnh κ của impact từ dữ liệu; regime thị trường; VaR/ES danh mục trên lịch sử ngày SSI | chỉ làm khi A/B/C đã có bằng chứng kiểm chứng đầy đủ |
| **Hướng phát triển (không làm)** | VPIN, GARCH intraday, ML anomaly, multi-user/auth, Redis, Kafka, đặt lệnh thật | ghi vào chương 9 báo cáo |

## 3. Ba câu trả lời — định nghĩa "xong"

**A. Khối ngoại gom âm thầm** — Với mỗi mã và mỗi phút, hệ thống trả lời: dòng ròng ngoại phút này bất thường đến mức nào so với *cùng khung giờ* các phiên trước (robust z), tích lũy có bền không (CUSUM), và có "âm thầm" không (giá không chạy tương xứng). Alert có giải thích: số liệu, ngưỡng, biến xác nhận, nguồn NEO.

**B. Bẫy thanh khoản** — Với mỗi mã, hệ thống đo được: lượng depth biến mất *không do khớp lệnh* (cancel), các "bức tường" lớn bị rút khi giá tiến lại gần (pull event), thời gian depth hồi phục sau khi bị quét, và cờ "Trap" khi các dấu hiệu này cùng xuất hiện. Có giới hạn ghi rõ: snapshot 3 mức không thấy lệnh đơn lẻ.

**C. Lệnh lớn** — Người dùng nhập mã + chiều + giá trị (vd 10 tỷ). Hệ thống trả: % khớp được ngay trong 3 mức hiển thị và VWAP; chi phí ước lượng tổng (khoảng bps và VND, theo κ ∈ [0.5, 1.0]); số phút/phiên cần nếu giữ participation ≤ ρ; vượt trần/sàn không; PASS/WARN/REJECT theo từng limit kèm lý do. Sau đó có thể "chạy mô phỏng" trên dữ liệu tiếp theo (replay) và xem TCA so với ước lượng.

## 4. Kiến trúc

```text
┌───────────────────── EC2 (Elastic IP, ap-southeast-1) ─────────────────────┐
│  NEO WS ─┐                                                                  │
│  NEO REST┼─► collector ──► bronze/YYYY-MM-DD/{NEO,SSI}/{topic}-HH.jsonl.zst │
│  SSI REST┘     │                 │  (+ _conn events, local seq)             │
│                └─ heartbeat ─► ops.collector_health (optional)              │
└──────────────────────────────────┬──────────────────────────────────────────┘
                                   │ nightly sync (aws s3 sync / rsync)
                                   ▼
┌──────────────────────────── docker compose ──────────────────────────────────┐
│ engine  (Source = LiveSource | ReplaySource, event-time clock)               │
│   normalize → DQ → snapshots ─► bars(15s,1m) ─► A Foreign / B Book ─► alerts │
│                                     └─► sim-order jobs (fills, TCA)          │
│ db      TimescaleDB pg16 (ref, mkt, flow, deriv, analytics, exec, risk, ops) │
│ api     FastAPI REST (pre-trade C on request; static web/dist; no console WS)│
│ web     Vite + React SPA (8 modules, DESIGN.md; REST + poll)                 │
│ collector (profile "live" only)                                              │
└──────────────────────────────────────────────────────────────────────────────┘
Default for grader: `make demo` = db + engine(REPLAY data_sample/) + api + web
```

**Quyết định kiến trúc (ADR tóm tắt)**

| # | Quyết định | Lý do |
|---|---|---|
| ADR-1 | Bronze = file JSONL nén zstd, không lưu raw vào Postgres | Raw là bằng chứng + nguồn replay; file rẻ, append-only, dễ đóng gói `data_sample/` |
| ADR-2 | Một process `engine` thay cho normalizer/analytics/risk riêng; không Redis | 30–50 mã, asyncio đủ; ít thứ deploy, dễ tái lập |
| ADR-3 | `Source` interface (Live/Replay), engine chỉ biết event-time | Replay tất định ⇒ test được, demo ngoài giờ, chấm được dù IP bị khóa |
| ADR-4 | Lưu `timestamptz` (tuyệt đối), mọi hiển thị/`session_date` theo `Asia/Ho_Chi_Minh` | Không mơ hồ; đáp ứng yêu cầu múi giờ, giải thích trong báo cáo |
| ADR-5 | Giá chuẩn hóa về **VND nguyên** (`NUMERIC(18,2)`), khối lượng `BIGINT`, Decimal trong Python cho tiền | Tránh lỗi nghìn đồng vs đồng giữa NEO/SSI |
| ADR-6 | NEO là nguồn cho mọi analytics/alert/risk; SSI chỉ cho backfill lịch sử, reference, reconciliation | Đáp ứng "NEO là cốt lõi" (giới hạn 50/100 nếu vi phạm) |
| ADR-7 | Không có client đặt lệnh trong code; test guard chặn mọi path chứa "order" của NEO | Quy định an toàn §8 đề thi |
| ADR-8 | Bars cố định 15s/1m trước mọi thống kê rolling | Dữ liệu stream không cách đều |
| ADR-9 | Baseline theo slot thời gian trong phiên (time-of-day) | Mùa vụ trong ngày (U-shape) |
| ADR-10 | Collector tách khỏi engine, chạy 24/7 trên EC2 | Đường găng là thu dữ liệu; engine có thể sửa/replay lại sau |

## 5. Cấu trúc repo

```text
undercurrent/
├── README.md                      # cài đặt, chạy, giới hạn (yêu cầu đề)
├── pyproject.toml / uv.lock       # Python 3.12, uv
├── Makefile                       # make demo | live | test | lint | replay DATE=…
├── .env.example                   # KHÔNG có secret thật
├── docker-compose.yml             # db, engine, api, web (+ collector profile live)
├── configs/
│   ├── universe.yaml              # mã theo dõi, chỉ số, hợp đồng
│   ├── analytics.yaml             # cửa sổ, ngưỡng, baseline
│   ├── limits.yaml                # hạn mức pre-trade/portfolio
│   ├── market_rules.yaml          # tick, lot, band, session (VN)
│   └── fees.yaml                  # phí, thuế (cấu hình được)
├── src/undercurrent/
│   ├── common/                    # settings, logging (structlog), clock, tz, money, errors
│   ├── market_rules/              # tick_size(), price_band(), session_phase(), lot rounding
│   ├── providers/
│   │   ├── base.py                # Protocol: RestClient, StreamClient
│   │   ├── neo/                   # auth.py, rest.py, stream.py, mapper.py, schemas.py
│   │   └── ssi/                   # auth.py, rest.py, mapper.py, schemas.py
│   ├── collector/                 # main.py, bronze_writer.py, rate_limiter.py, health.py
│   ├── sources/                   # base.py (Source), live.py, replay.py
│   ├── normalize/                 # canonical models (pydantic), unit/tz normalization
│   ├── dq/                        # dedup, gap, stale, ordering, validity, issue sink
│   ├── store/                     # db engine, repositories, migrations (alembic)
│   ├── bars/                      # bar builder 15s/1m, baselines by slot
│   ├── analytics/
│   │   ├── stats.py               # robust_z, mad, percentile, ewma, cusum (pure)
│   │   ├── foreign_flow.py        # Module A
│   │   ├── book.py                # Module B (spread_ticks, depth, obi, ofi, phantom)
│   │   └── alerts.py              # rule engine, cooldown, explanation payload
│   ├── execution/
│   │   ├── impact.py              # walk_book, sqrt_impact, schedule
│   │   ├── pretrade.py            # Module C + limit gate
│   │   ├── simulator.py           # participation-capped fills
│   │   └── tca.py
│   ├── risk/                      # portfolio.py, concentration.py, liquidity.py, stress.py
│   ├── recon/                     # neo_vs_ssi.py, session_report.py
│   ├── engine/                    # main.py (pipeline wiring), state.py
│   └── api/                       # FastAPI app, routers, schemas, ws
├── web/                           # Vite + React + TS; AG Grid, dockview, ECharts; DESIGN tokens
├── tests/
│   ├── unit/                      # công thức, market rules, mappers (fixtures tính tay)
│   ├── property/                  # hypothesis: bất biến OBI∈[-1,1], walk_book…
│   ├── integration/               # db, replay end-to-end, api
│   ├── faults/                    # fault injection: drop WS, dup, out-of-order, bad unit
│   └── fixtures/                  # bronze nhỏ ghi thật (đã ẩn danh)
├── data_sample/                   # 3–5 phiên bronze nén (bản nộp chạy được)
├── notebooks/validation/          # event study, recon, TCA accuracy (xuất hình cho báo cáo)
├── docs/                          # PLAN, FORMULAS, schema.sql, DATA_DICTIONARY, ADR, LIMITATIONS
├── infra/ec2/                     # bootstrap.sh, systemd unit, sync script
└── report/                        # báo cáo, hình, bảng
```

## 6. Stack

| Lớp | Chọn | Ghi chú |
|---|---|---|
| Ngôn ngữ | Python 3.12 (toàn bộ logic) | Đề yêu cầu Python; frontend TS chỉ là UI |
| Quản lý gói | uv | `uv sync`, `uv run` |
| Mô hình dữ liệu | pydantic v2 | validate payload, canonical models |
| Async / mạng | asyncio, `websockets` (NEO ingest only), `httpx` | rate limiter token-bucket 5 rps/client NEO; console = REST + poll |
| Số liệu | numpy, pandas | Decimal cho tiền/giá trong canonical; float64 trong analytics |
| DB | TimescaleDB (pg16), SQLAlchemy 2 Core + psycopg3, Alembic | |
| Nén | zstandard | bronze `.jsonl.zst` |
| Log | structlog (JSON) | mỗi log có `provider`, `symbol`, `session_date` |
| API | FastAPI + uvicorn | REST `/v1`; may mount static `web/dist`; no console WebSocket |
| Web | Vite, React, TypeScript, AG Grid Community, dockview, ECharts, TanStack Query, CSS variables (`docs/DESIGN.md`) | 8 modules; served as static files |
| Test | pytest, hypothesis, pytest-asyncio, Playwright (UI smoke) | |
| Chất lượng | ruff (lint+format), mypy (strict cho `analytics/`, `execution/`, `market_rules/`) | pre-commit |
| CI | GitHub Actions: lint, type, test (không cần secret) | |

## 7. Dữ liệu

**Universe**: 30 mã VN30 (lấy thành phần qua SSI IndexComponents hoặc NEO lúc khởi động, lưu vào `ref.instrument`, không hardcode) + chỉ số VNINDEX, VN30 + VN30F1M. Có thể thêm 5–10 mã midcap thanh khoản kém để Module B/C có tình huống khó.

| Nhóm | Nguồn | Cách lấy | Tần suất | Dùng cho |
|---|---|---|---|---|
| Quote L3 cổ phiếu | NEO WebSocket market stream | stream | mỗi message | B, C, sim, bars |
| Khối ngoại (buy/sell vol/val, room) | NEO (stream nếu có, không thì REST stock-detail) | stream / REST xoay vòng ≤ 2 rps | 5–15 s | A |
| Chỉ số, breadth | NEO | stream/REST | 5–15 s | bối cảnh, beta, stress |
| Phái sinh VN30F1M | NEO | stream | mỗi message | basis (tùy chọn) |
| Lịch sử ngày (OHLCV, khối ngoại, 120 phiên) | SSI DailyOhlc / DailyStockPrice | REST, 1 lần + mỗi tối | EOD | ADV20, σ ngày, beta, baseline ngày |
| Dữ liệu đối soát | SSI (stream hoặc REST intraday) | near-real-time / EOD | 1 phút / cuối phiên | recon |
| Danh mục | mô phỏng (configs / UI) | — | — | risk, pre-trade |

**Ngày 0 — việc bắt buộc trước khi code mapper**: mở tài liệu NEO (overview, stock-detail, market-stream), ghi vào `docs/NEO_FIELDS.md`: tên trường thật, đơn vị giá (đồng hay nghìn đồng), khối lượng (cổ phiếu hay lô), timestamp (epoch ms? chuỗi? múi giờ?), trường lũy kế vs tức thời, có khối ngoại trong stream không, giới hạn số mã/kết nối, cơ chế JWT (thời hạn, refresh), heartbeat. Ghi lại 1 message mẫu thật cho mỗi topic vào `tests/fixtures/`.

## 8. Kiểm chứng (tiêu chí 6 + bằng chứng cho tiêu chí 2, 3)

| Loại | Nội dung | Bằng chứng trong báo cáo |
|---|---|---|
| Unit | mọi công thức với fixture tính tay (Excel/tay) | bảng test + coverage `analytics/ execution/ market_rules/` ≥ 90% |
| Property | OBI, WOBI ∈ [−1,1]; walk_book đơn điệu theo Q; impact tăng theo Q; tick_size đúng band | log hypothesis |
| Determinism | replay cùng input 2 lần ⇒ cùng hash danh sách alert/bars | test `test_replay_determinism` |
| Fault injection | drop WS 30s, message trùng, sai thứ tự, payload hỏng, sai đơn vị ×1000, JWT hết hạn | bảng: lỗi bơm vào → DQ issue → UI "Degraded" |
| Recon | NEO vs SSI: close, total vol/val, foreign net mỗi mã mỗi phiên | bảng tỷ lệ khớp, phân phối độ lệch |
| Coverage dữ liệu | số phiên, số message, % gap theo phút, độ trễ recv−exchange | bảng + histogram |
| Event study A/B | alert vs baseline cùng giờ không alert: forward return 5/15/30 phút, Δspread, Δdepth | median, n, CI bootstrap; không tuyên bố quá mức |
| Độ nhạy | ngưỡng z ∈ {2.5,3,3.5}, cửa sổ baseline {5,10 phiên} | số alert, ổn định |
| C accuracy | 50–100 lệnh giả lập/ngày ngẫu nhiên kích thước 0.5–20 tỷ: dự báo vs sim | MAE bps, % nằm trong khoảng [κ0.5,κ1.0] |
| UI | Playwright smoke: đủ modules load, trạng thái no-data/disconnected | screenshots |

## 9. Lộ trình theo phase (không gắn ngày)

Nguyên tắc:
- **Thu dữ liệu bắt đầu ngay khi collector (F001) ổn định và chạy liên tục**, song song với mọi phase sau. Không có ngày dừng cố định: thu tối thiểu **20 phiên** (≥ 10 để chọn ngưỡng/train, phần còn lại để validation), càng nhiều càng tốt.
- **Train/validation chia theo thứ tự phiên**, cố định trong `configs/analytics.yaml` (`split.train_sessions`), không bao giờ chọn ngưỡng trên phiên validation.
- Một phase chỉ đóng khi đạt **exit criteria**. Không chuyển phase khi test đỏ hoặc spec chưa converge.

| Phase | Nội dung | Feature | Phụ thuộc | Exit criteria |
|---|---|---|---|---|
| **P0 — Nền móng** | Repo; `docs/NEO_FIELDS.md` từ docs chính thức; EC2 (Elastic IP, chrony, UFW) | — | — | NEO_FIELDS điền đủ (đơn vị giá/khối lượng, timestamp, auth, WS); 1 message mẫu thật mỗi topic trong `tests/fixtures/` |
| **P1 — Thu dữ liệu** | Collector NEO WS + REST fallback, bronze zstd, reconnect/JWT refresh, health, systemd, sync; SSI backfill 120 phiên | F001 | P0 | 3 phiên liên tiếp thu đủ (≥ 95% mã có dữ liệu mỗi phút CONT), test ngắt mạng 30 s tự hồi phục, `make health` xanh → **bắt đầu đếm phiên** |
| **P2 — Dữ liệu sạch & replay** | Normalize, DQ, store, market rules; bars 15s/1m, baseline theo slot, engine + ReplaySource | F002, F003 | P1 (có ≥ 1 phiên) | Replay mọi phiên đã thu; DQ report mỗi phiên; test determinism xanh; re-ingest không trùng |
| **P3 — Hai câu hỏi đầu (A, B)** | Foreign Flow Radar; Book Integrity / Liquidity Trap; alert engine + explanation | F004, F005 | P2, ≥ 5 phiên (baseline) | Metrics + alert trên mọi phiên; soát tay ≥ 5 pull event và ≥ 5 alert A khớp dữ liệu thô; ngưỡng chọn trên phiên train |
| **P4 — Câu hỏi thứ ba (C) & thực thi** | Pre-trade impact + limit gate; simulator, TCA, portfolio risk | F006, F007 | P2 (C dùng baseline volume) | Ví dụ lệnh 10 tỷ khớp tính tay; batch 100 lệnh giả lập ra bảng MAE/bias/coverage |
| **P5 — Sản phẩm** | API REST `/v1` (+ health/book slot fields); Vite web console 8 modules + phương pháp; basis VN30F1M | F008, F009 (+ basis trong F004/F009) | P3, P4 | `make demo` trên replay hiển thị đủ modules; Playwright smoke xanh; trạng thái NO_DATA/DEGRADED hiển thị đúng |
| **P6 — Kiểm chứng & bàn giao** | Recon NEO↔SSI, fault injection, event study, độ nhạy, accuracy C; data_sample, README, CI, báo cáo, video | F010, F011 | P5 và ≥ 20 phiên | Đủ mọi bảng/hình kiểm chứng ở §8; máy sạch chạy `make demo` < 5 phút; gitleaks sạch; báo cáo 8–12 trang |
| **P7 — Nâng cao (tùy chọn)** | Hiệu chỉnh κ impact từ dữ liệu (hồi quy Δmid theo OFI/khối lượng có dấu theo bucket kích thước), regime thị trường, VaR/ES lịch sử ngày | thêm F012+ | P6 | Mỗi mục có spec, test, bằng chứng; không làm giảm DoD đã đạt |

Có thể làm song song khi chờ đủ phiên: P4 (chỉ cần baseline volume) và phần khung của P5 (API skeleton, layout web) trong lúc P3 chờ đủ 5 phiên baseline.
## 10. Checklist vận hành mỗi ngày giao dịch [C]
- 08:30 collector đã chạy (systemd `active`), JWT còn hạn, log "subscribed N symbols".
- 09:20 file bronze giờ 09 đang tăng dung lượng; `make health` trên EC2: msg/s > 0 cho ≥ 95% mã.
- 15:05 đóng file, chạy `sync_bronze.sh` (S3/rsync), chạy SSI EOD backfill, `make dq-report DATE=today` → lưu `reports/dq/DATE.md`.
- Nếu mất kết nối > 2 phút: ghi vào `docs/INCIDENTS.md` (bằng chứng xử lý sự cố cho báo cáo).

## 11. Màn hình web (5)
1. **Overview / Health** — tên sản phẩm, mục tiêu, người dùng; mode LIVE/REPLAY; last update GMT+7; trạng thái NEO/SSI; DQ OK/Degraded; 3 KPI tổng (số alert A/B hôm nay, % mã có trap flag, khối ngoại ròng VN30); heatmap mã × chỉ báo.
2. **Foreign Radar** — bảng xếp hạng mã theo z/CUSUM; chart ΔNFV theo phút + giá + dải baseline; room; explanation alert.
3. **Book Integrity** — chọn mã: ladder L3 theo thời gian (heat), spread ticks, depth VND, OBI, cancel ratio, pull events đánh dấu trên chart giá; trap flag + giải thích.
4. **Order Ticket / Pre-trade** — nhập mã, chiều, giá trị/khối lượng, ρ; kết quả: walk-the-book, cost range, lịch thực thi, bảng limit PASS/WARN/REJECT; nút "Mô phỏng" → blotter.
5. **Blotter / Recon / Portfolio** — lệnh mô phỏng + TCA (dự báo vs thực hiện), danh mục (NAV, HHI, liquidity days, stress), bảng recon NEO↔SSI theo phiên.
Mọi màn hình: footer "Công cụ phân tích học thuật, không phải khuyến nghị đầu tư" + link "Phương pháp & giới hạn".

## 12. Khung báo cáo ↔ rubric

| Chương báo cáo (đề §12) | Nguồn nội dung | Tiêu chí rubric |
|---|---|---|
| 1. Tóm tắt điều hành | §0–3 | 1 (15) |
| 2. Vấn đề & người dùng | §1 | 1 |
| 3. Thiết kế sản phẩm | §4–6, ADR, sơ đồ (stack-diagram) | 4 (20) |
| 4. Dữ liệu NEO API | §7, NEO_FIELDS, DATA_DICTIONARY, DQ report, coverage | 2 (20) |
| 5. Phương pháp | FORMULAS.md, lý do chọn, ngưỡng có cơ sở | 3 (20) |
| 6. Triển khai sản phẩm | screenshots 5 màn hình, xử lý lỗi | 5 (10) |
| 7. Kiểm thử & kết quả | §8 tất cả bảng | 6 (10) |
| 8. Hạn chế & trách nhiệm | LIMITATIONS.md | 3, 6 |
| 9. Hướng phát triển | §2 hàng cuối | — |
| 10. Kết luận | | 7 (5) |

## 13. Rủi ro & phương án

| Rủi ro | Khả năng | Tác động | Phương án |
|---|---|---|---|
| NEO stream không có khối ngoại | TB | A yếu | REST stock-detail xoay vòng 30 mã ở ≤ 2 rps (≈15 s/vòng); ghi rõ là near-real-time |
| JWT hết hạn giữa phiên | Cao | mất dữ liệu | refresh chủ động trước hạn 5 phút; test fault |
| EC2 IP đổi | Thấp (nếu có Elastic IP) | mất NEO | Elastic IP; alarm CloudWatch |
| Mất phiên do lỗi | TB | ít phiên hơn | thu liên tục không đặt ngày dừng, mục tiêu ≥ 20 phiên sạch |
| Số liệu NEO vs SSI khác định nghĩa | Cao | recon nhiễu | so ở mức bar/EOD, tolerance theo field, báo cáo trung thực |
| Scope trượt | TB | lõi A/B/C chưa đạt mà làm phần phụ | phase gate §9: P7 chỉ mở khi P6 đạt; mọi tính năng mới phải có đặc tả và test trước khi làm |

## 14. Definition of Done (toàn dự án)
- `git clone` → `cp .env.example .env` → `make demo` trên máy sạch ⇒ web lên ở :3000 với dữ liệu replay trong < 5 phút.
- `make test` xanh; `make lint` xanh; gitleaks sạch; không có endpoint đặt lệnh.
- 3 câu hỏi A/B/C trả lời được trên UI, mỗi kết quả có giải thích + nguồn + timestamp GMT+7.
- Báo cáo có đủ bảng ở §8; README có cài đặt, cấu hình, chạy, cấu trúc dữ liệu, giới hạn.
