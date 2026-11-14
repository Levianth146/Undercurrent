# NEO_FIELDS — provider facts (fill on day 0 from the official docs)

Doc URLs: overview · getting-started/introduction · market/stock-detail · streaming/market-stream (neoinvest.vpbanks.com.vn/neo-openapi/docs/…). Record the date you read them; NEO may update.

## Connection & limits
| Item | Value | Source URL / date |
|---|---|---|
| REST base URL (prod) | | |
| WS URL | | |
| Auth flow (how JWT is obtained) | | |
| Token lifetime / refresh | | |
| IP whitelist behaviour (error code when wrong IP) | | |
| Rate limit | 5 req/s per client (exam text) — confirm | |
| WS subscribe message format | | |
| Max symbols per subscription / connection | | |
| Heartbeat / ping interval | | |
| Error codes seen | | |

## Topic: <market stream topic name>
| NEO field | Canonical field | Unit (VND? nghìn? shares? lots?) | Cumulative? | Example | Notes |
|---|---|---|---|---|---|
| | symbol | | | | |
| | exchange_ts | (epoch ms? string? tz?) | | | |
| | last_px | | | | |
| | cum_vol / cum_val | | yes | | |
| | bid_px_1..3 / bid_qty_1..3 | | | | |
| | ask_px_1..3 / ask_qty_1..3 | | | | |
| | ref/ceil/floor | | | | |
| | foreign buy/sell vol/val | | ? | | present in stream? |
| | room remaining / total | | | | |
| | session status | | | | |

## Topic: stock-detail (REST)
(same table)

## Index / derivatives
(same table)

## SSI FastConnect Data
| Endpoint | Purpose | Fields used | Units | Notes |
|---|---|---|---|---|
| IndexComponents | universe | | | |
| DailyOhlc / DailyStockPrice | history, ADV, σ, beta, daily foreign | | | |
| intraday (optional) | recon | | | |

## Market rules confirmations
- Tick sizes, bands, sessions confirmed against: <source>, <date>.
