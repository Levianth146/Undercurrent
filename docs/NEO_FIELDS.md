# NEO_FIELDS — provider facts

Source: NeoAPI Docs v1.0.0, https://neoinvest.vpbanks.com.vn/neo-openapi/docs/… — read 2026-11-15; live probe from EC2 2026-11-15 (Sunday, market closed).
Status legend: ✅ from docs · 🔎 must be confirmed on EC2 with `scripts/neo_probe.py` (docs silent/ambiguous) · ⚠ design impact.

## 1. Connection & limits

| Item | Value | Source |
|---|---|---|
| REST base (prod) | `https://neoapi.vpbanks.com.vn/neo-api/` | overview ✅ |
| REST base (UAT) | `https://neopro-uat.vpbanks.com.vn/neo-api/` | overview ✅ |
| Auth endpoint | `POST https://external.vpbanks.com.vn/auth/token` (different host!) | 1.1 ✅ |
| Auth body | `{"username": "<số lưu ký>", "password": "<mật khẩu>"}` | 1.1 ✅ |
| Auth response | `data.access_token`, `token_type=Bearer`, `refresh_token`, `expires_in=10800` (3 h) | 1.1 ✅ |
| Token refresh | `refresh_token` returned but **no refresh endpoint documented** → re-login before expiry (plan: at `expires_in − 15 min`) | 🔎 ⚠ |
| Required REST headers | `Authorization: Bearer <jwt>`, `x-device: <id>`, `x-devicetype: <Chrome/…>` | overview ✅ |
| Response envelope | `status` (1 ok / 0 fail), `code`, `message`, `timestamp` (`"YYYY-MM-DD HH:mm:ss"`, local), `data` (paged: `data.content[]`, `totalPages`, `last`…) | overview ✅ |
| Rate limit | 5 requests/second per client | overview ✅ |
| IP whitelist | account is bound to registered IP(s); other IPs rejected | overview ✅ (error code 🔎) |
| WS market data | **`wss://neoapi.vpbanks.com.vn/stock-stream/broker`** (docs say ws://, but ws:// redirects to https → only wss works) | probe 2026-11-15 ✅ |
| WS trading stream | `/trading-stream/broker` — **NOT USED** (orders/assets; out of scope) | 6.1 ✅ |
| WS auth | ⚠ **differs from docs**: send JWT in the **handshake header** `Authorization: Bearer <jwt>` (+ `x-device`, `x-devicetype`, `Origin: https://neoinvest.vpbanks.com.vn`). The documented `{"action":"auth"}` message gets **no reply**. | probe 2026-11-15 ✅ (variant D) |
| WS subscribe | `{"type":"sub","channel":"<ch>","listId":[…]}` sent as **JSON text**; unsub: `"type":"unsub"` | 6.2 ✅ probe ✅ |
| WS payload format | ⚠ **binary Apache Avro records, not JSON**. Frame = zigzag-varint `type_id`, then fields in documented order; nullable fields are unions (`0x00` = null, `0x02` = value); strings = zigzag length + UTF-8. `type_id 13` = `marketSession`. Other type ids and numeric field types (long vs double) 🔎 from weekday frames | probe 2026-11-15 ✅ |
| Max symbols per `listId` / per connection | not documented (error `NEOINP000021` "max 10 stock codes" exists for some API) | 🔎 ⚠ test 30 at once vs batches of 10 |
| Heartbeat / ping | not documented | 🔎 (rely on WS ping/pong; detect silence > 60 s in CONT) |
| Error codes | `NEOINP000000` ok, `…401` unauthorized, `…403` forbidden, `…404`, `…500`, `…111` timeout, `…004` empty; auth fail `IABNOT001` | 7.2 ✅ |

## 2. WebSocket channels (market stream)

| Channel | listId | Use in Undercurrent |
|---|---|---|
| `stockInfo` | stock codes (VPB, HPG…) | **core**: L3 book, last trade, cumulative vol/val, ref/ceil/floor, **foreign flow + room** |
| `marketInfo` | VNINDEX, VN30, HNXINDEX, UPCOMINDEX, VNXALL, HNX30 | index value, breadth, `marketStatus`, `indexTime` |
| `marketSession` | HOSE, HNX, UPCOM, FU, BOND | session phase + `time` (ISO) → `phase` column |
| `marketVolume` | same as marketInfo | index cumulative + delta volume |
| (futures) | `stockInfo` with KRX futures code (e.g. `41I1GB000`)? | 🔎 test on a weekday; fallback REST `fuStockDetail` |

### 2.1 `stockInfo` → canonical (`mkt.quote_snapshot`, `flow.foreign_snapshot`)

| NEO field | Canonical | Unit | Cumulative? | Example | Notes |
|---|---|---|---|---|---|
| `symbol` | `symbol` | — | | `HPG` | |
| — | `exchange_ts` | — | | — | ⚠ **no timestamp in payload** → use `recv_ts` (see §5) |
| `ceilingPrice` / `floorPrice` / `refPrice` | `ceil_px` / `floor_px` / `ref_px` | **VND** | | 31900 / 27800 / 29850 | ✅ prices already in đồng |
| `bidPrice1..3` / `bidVol1..3` | `bid_px_k` / `bid_qty_k` | VND / shares | | `"29750.0"` / 293000 | ⚠ `bidPrice1`,`askPrice1` are **strings**, may be `"ATO"`/`"ATC"` |
| `askPrice1..3` / `askVol1..3` | `ask_px_k` / `ask_qty_k` | VND / shares | | `"29800.0"` / 4000 | same as above |
| `closePrice` | `last_px` | VND | | 29800 | "giá khớp gần nhất" |
| `closeVol` | `last_vol` | shares | | 200 | volume of last match 🔎 (lot or share? example 200 → shares) |
| `openPrice` / `highPrice` / `lowPrice` / `averagePrice` | `open_px` / `high_px` / `low_px` / (avg) | VND | | 30000 / … / 29954 | |
| `priceChange` / `percentPriceChange` | (derived, not stored) | VND / % | | -50 / -0.17 | |
| `totalTradingVolume` | `cum_vol` | shares | **yes (intraday)** | 5736600 | |
| `totalTradingValue` | `cum_val` | VND | **yes** | 171836675000 | |
| `totalBidQTTY` / `totalAskQTTY` | (optional) | shares | | null | often null |
| `foreignBuyVolume` / `foreignSellVolume` | `cum_buy_vol` / `cum_sell_vol` | shares | **yes** 🔎 | 58900 / 679962 | |
| `foreignBuyValue` / `foreignSellValue` | `cum_buy_val` / `cum_sell_val` | VND | **yes** 🔎 | 1755220000 / 20262867600 | |
| `foreignNetValue` | (check = buy − sell) | VND | yes | -18507647600 | DQ cross-check |
| `foreignRemain` / `foreignRoom` | `room_remaining` / `room_total` | shares | | 2239929932 / 3760978268 | |
| `breakEvenPoint` | — | | | 0 | CW only, ignore |

🔎 **Full snapshot or partial update?** Docs show a full object; must confirm whether each message carries all fields or only changed ones. If partial → mapper must merge into last known state per symbol before writing a snapshot. ⚠ critical for Module B.

### 2.2 `marketInfo`

| NEO field | Canonical (`mkt.index_snapshot`) | Example | Notes |
|---|---|---|---|
| `indexCode` | `symbol` | VNXALL | |
| `dateString` + `indexTime` | `exchange_ts` | `2025-09-04` + `14:45:10` | local time (Asia/Ho_Chi_Minh) ✅ usable as event time |
| `indexValue` | `index_value` | `"2940.76"` | ⚠ string |
| `indexChange` / `indexPercentChange` | `change_pct` | 28.76 / 0.99 | |
| `totalVolume` / `totalValue` | `cum_vol` / `cum_val` | 1409435068 / 40950926697530 | cumulative |
| `marketStatus` | `session_state` | `PT` | ATO, LO, ATC, PT, C |
| `advances`/`declines`/`noChange`/`numberOfCe`/`numberOfFl` | breadth | 229/154/83/8/1 | |

### 2.3 `marketSession`

| NEO field | Use | Example |
|---|---|---|
| `marketCode` | HOSE/HNX/UPCOM/FU | HOSE |
| `marketStatus` | phase: `PRE, ATO, LO, ATC, PLO, PT, C` → map: ATO→ATO, LO→CONT_AM/CONT_PM (by clock), ATC→ATC, PT/PLO→PT, C→CLOSED, PRE→PRE | C |
| `rawMarketStatus` | exchange raw code (keep in `meta`) | K |
| `time` | ISO local time of the session change | `2025-09-04T15:00:00` |

## 3. REST endpoints used

| Endpoint | Purpose | Key params | Notes |
|---|---|---|---|
| `GET /stock/stockDetailByIndex?indexCode=VN30` | **universe** (30 constituents) + snapshot | pageSize ≤ 1000 | replaces SSI IndexComponents ✅ |
| `GET /stock/stockDetail?symbols=…` | REST snapshot / gap fill / foreign fallback | `marketCode`, `symbols`, `stockType=ST` | same fields as stockInfo + `tradingDate` (`dd/MM/yyyy`), `tradingStatus`, `listedShare`, `events[]` |
| `GET /stock/fuStockDetail?stockType=FUVN30` | futures (basis, F012) | `symbols` | prices in **index points**; `lastTradingDate`, `maturityDate` (`dd/MM/yyyy`), `openInterest`; ⚠ `averagePrice`, foreign values in example look mis-scaled 🔎 |
| `GET /market/marketStatus?marketCode=ALL` | phase at startup | | PRE, ATO, LO, ATC, PLO, C |
| `GET /market/intradayMarketIndex?indexCode=VN30` | index intraday series (backfill after gaps) | | `index[]` with `indexTime`, `totalVolume`, `volume` |
| `GET /market/marketIndexDetail?indexCode=ALL` | index snapshot | | |
| `GET /stock/stockList?marketCode=ALL` | reference data | | includes futures/bond futures codes |
| `GET /market/indexList` | index catalogue | | |
| ❌ `/trading/orders` (POST/PUT/DELETE), trading-stream, asset/account APIs | **never used** (simulation only) | | guarded by `test_no_trading.py` |

**No historical daily endpoint in NEO** → SSI FastConnect stays the source for ≥120-session history (ADV20, σ_d, beta, daily foreign NFV). ✅ justifies SSI use.

## 4. Market rules confirmations
- Prices in VND confirmed by examples (HPG 29,800; tick 50 for 10,000–49,950 consistent). Tick/band table still to confirm against HOSE rules: 🔎
- Session codes from NEO: `PRE, ATO, LO, ATC, PLO, PT, C`.
- Futures: `lastTradingDate` (e.g. 18/09/2025, Thursday) = expiry for basis §D3; `maturityDate` = next day.
- ⚠ **Futures use KRX-format codes**, not `VN30F2512`: `41I1GB000` (VN30 11/2026, last trading 19/11/2026), `41I1GC000` (12/2026, 17/12/2026), `41I1H3000` (03/2027), `41I1H6000` (06/2027). Front month = contract with the smallest `lastTradingDate` ≥ today; roll the day after `lastTradingDate`. Never parse the month from the code.
- Universe VN30 (2026-11-15): ACB, BID, BSR, CTG, FPT, GAS, GVR, HDB, HPG, LPB, MBB, MCH, MSN, MWG, SAB, SHB, SSB, SSI, STB, TCB, TCX, VCB, VHM, VIB, VIC, VJC, VNM, VPB, VPL, VRE (resolve daily from REST; do not hardcode).

## 5. ⚠ Design implications (update specs/plans accordingly)
1. **Event time.** `stockInfo` has no exchange timestamp. Use `recv_ts` (EC2 clock, chrony-synced) as `exchange_ts` for quotes/foreign, and record `ts_source='RECV'` in `quality_flags`/`meta`. Index/session channels have exchange times (`indexTime`, `time`) → `ts_source='EXCHANGE'`. Consequences: the `LATE` DQ check applies only to index/session; replay ordering uses `recv_ts` + `seq`; latency report measures index lag only.
2. **Dedup.** Without exchange ts, identical consecutive payloads are true duplicates only if received within the same connection/seq neighbourhood: dedup key `(provider, symbol, payload_hash)` within a 2 s window; keep the first.
3. **Partial vs full messages** (🔎): if partial, add a per-symbol state merger in the mapper; snapshots written only from merged full state.
4. **String prices** `bidPrice1/askPrice1` (`"29750.0"`, `"ATO"`, `"ATC"`): parse to Decimal; non-numeric → None + phase-aware flag (expected in ATO/ATC, `MALFORMED` otherwise).
5. **Foreign flow is in the stream** → no REST polling needed for Module A; REST `stockDetail` only for gap fill after reconnect.
6. **Token**: 3 h lifetime → at least 2 re-logins per trading day. Because WS auth is in the handshake header, a new token requires a **reconnect** (plan: reconnect at token refresh, outside burst periods, e.g. during lunch break).
7. **Universe** from `stockDetailByIndex?indexCode=VN30` (NEO) at startup; SSI only for history + reconciliation.
8. **Transport**: `wss://` only (confirmed). Never log the token or handshake headers.
9. **Binary Avro decoding**: `providers/neo/avro.py` = schema-less decoder driven by per-`type_id` field lists taken from the docs (field order) + types confirmed from recorded frames. Bronze stores the **raw bytes base64-encoded** (`"b64"`) so decoding can be fixed and replayed later. Unknown `type_id` → keep raw, DQ `MALFORMED` (info), never drop.
10. **Subscribe snapshot**: right after `sub`, the server pushes the current state (marketSession for HOSE/HNX/UPCOM/FU arrived immediately, even on Sunday). Treat the first frame per key after (re)connect as a snapshot.

## 6. SSI FastConnect Data (supplementary: history, reference, reconciliation)

Source: https://guide.ssi.com.vn/ssi-products/fastconnect-data/api-specs — read 2026-11-15. Base: `https://fc-data.ssi.com.vn/api/v2/Market/`.

| Item | Value | Status |
|---|---|---|
| Auth | `POST AccessToken` body `{consumerID, consumerSecret}` → `accessToken` (sample nests it under `data`; field table says top level → parse both) | docs ✅ / 🔎 shape |
| Auth header | `Authorization: Bearer <accessToken>` | 🔎 (SDK convention) |
| Token lifetime | not documented | 🔎 |
| Paging | `pageIndex` 1–10, `pageSize` ∈ {10, 20, 50, 100, 1000} → max 10,000 rows per query | docs ✅ |
| Dates | `fromDate`, `toDate` as `dd/mm/yyyy`; responses `TradingDate` as `dd/mm/yyyy` | docs ✅ |
| Max date range per request | not documented → fetch in 30-day chunks per symbol | 🔎 |
| Rate limit | not documented → client limit 1 req/s, exponential backoff on errors | 🔎 |
| IP restriction | not documented (works from laptop?) | 🔎 |
| Numbers | samples show numbers; older help pages show strings (`"1"`) → mapper accepts both | 🔎 |
| Streaming | not documented on this page (token "can connect streaming"); SDK `ssi-fc-data` uses a SignalR stream — **not needed** for Undercurrent (NEO is the real-time source) | — |

### 6.1 Endpoints used
| Endpoint | Purpose in Undercurrent | Params |
|---|---|---|
| `GET IndexComponents` | cross-check VN30 universe vs NEO | `indexCode=VN30`, `pageIndex=1`, `pageSize=100` |
| `GET DailyStockPrice` | **main history source** → `ref.daily_bar` (ADV20, σ_d, β, daily foreign NFV) and EOD reconciliation | `Symbol`, `fromDate`, `toDate`, `market=HOSE`, paging |
| `GET DailyIndex` | VN30 / VNINDEX daily history → β and stress (§R) | `indexId=VN30`, dates, paging |
| `GET IntradayOhlc` | optional per-minute reconciliation (cum volume at minute end) | `symbol`, dates, `resollution` (sic), paging |
| `GET DailyOhlc` | fallback only (has fewer fields than DailyStockPrice) | |

### 6.2 `DailyStockPrice` → `ref.daily_bar` (provider = SSI)
| SSI field | Canonical | Unit | Notes |
|---|---|---|---|
| `Symbol` | `symbol` | | |
| `TradingDate` | `session_date` | `dd/mm/yyyy` | |
| `OpenPrice` / `HighestPrice` / `LowestPrice` / `ClosePrice` | `open_px` / `high_px` / `low_px` / `close_px` | VND | raw (unadjusted) |
| `ClosePriceAdjusted` | `meta.close_adj` → **use for returns (σ_d, β)** | VND | adjusted for corporate actions; ⚠ never compute returns on raw close |
| `RefPrice` / `CeilingPrice` / `FloorPrice` | `meta` | VND | band validation |
| `TotalMatchVol` / `TotalMatchVal` | `volume` / `value_vnd` | shares / VND | **normal matched only → use for ADV20** (consistent with NEO continuous trading) |
| `TotalDealVol` / `TotalDealVal` | `meta` | | put-through, excluded from ADV |
| `TotalTradedVol` / `TotalTradedValue` | `meta` | | includes odd lots |
| `ForeignBuyValTotal` / `ForeignSellValTotal` | `foreign_buy_val` / `foreign_sell_val` | VND | daily NFV context (§A8), recon vs NEO close |
| `ForeignBuyVolTotal` / `ForeignSellVolTotal` | `meta` | shares | |
| `ForeignCurrentRoom` | `meta` | shares | recon vs NEO `foreignRemain` |
| `NetBuySellVol` / `NetBuySellVal` | `meta` | | ⚠ docs table names it `Netforeivol` — check whether this is foreign net or total buy−sell 🔎 |
| `TotalBuyTrade(Vol)` / `TotalSellTrade(Vol)` | `meta` | | |
| `AveragePrice` | `meta` | VND | |

### 6.3 `DailyIndex` / ssi-sdk `MarketIndexSummary` → index history
`IndexId`, `TradingDate`, `IndexValue`, `Change`, `RatioChange`, `TotalMatchVol`, `TotalMatchVal`, `TotalDealVol/Val`, `TotalVol/Val`, `Advances`, `Declines`, `NoChanges`, `Ceilings`, `Floors`, `TradingSession`.

ssi-sdk 3 `get_index_summary_historical` returns `MarketIndexSummary` (no OHLC). Do **not** run equity OHLC or JUMP_EXCEEDS_BAND checks on index rows.

| Field | Notes |
|---|---|
| `index_value` / `index_change` / `index_change_percent` | primary index series |
| `total_match` / `total_match_value` | matched volume/value |
| `total_buy_foreign` / `total_sell_foreign` (+ `_value`) | often **0** on index summaries — not usable for daily foreign NFV |
| `net_purchases_foreign_value` / `net_purchases_foreign_volume` | **usable** foreign net on the index |
| `total_prop_buy` / `total_prop_sell` (+ `_value`) | proprietary trading; present on index summary |

### 6.4 Reconciliation fields (FORMULAS §Q)
| Check | NEO (last snapshot of session) | SSI `DailyStockPrice` |
|---|---|---|
| close | `closePrice` | `ClosePrice` |
| volume | `totalTradingVolume` | `TotalMatchVol` (🔎 NEO total may include put-through/odd lot → compare both) |
| value | `totalTradingValue` | `TotalMatchVal` |
| foreign buy/sell value | `foreignBuyValue` / `foreignSellValue` | `ForeignBuyValTotal` / `ForeignSellValTotal` |
| room | `foreignRemain` | `ForeignCurrentRoom` |

## 7. Fixtures to record on EC2 (`scripts/neo_probe.py`)
`tests/fixtures/neo/auth_ok.json` (token redacted) · `stock_detail_by_index_vn30.json` · `fu_stock_detail.json` · `market_status.json` · `ws_auth_ok.json` · `ws_stockInfo_*.jsonl` (≥ 60 s, 3 symbols) · `ws_marketInfo.jsonl` · `ws_marketSession.jsonl` · `ws_marketVolume.jsonl` · `probe_report.md` (answers to every 🔎 above).

F001 collector (`src/undercurrent/collector/`) consumes these scrubbed fixtures in unit tests; refresh weekday binary frames after Monday probe and update `configs/neo_type_ids.yaml`. Avro **field** decode remains F002. SSI history is feature `013-ssi-history-backfill`, not F001.
