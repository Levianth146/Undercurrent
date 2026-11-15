# NEO probe report — 2026-11-15T08:37:07.373347+00:00

## REST
- `stock_detail_by_index_vn30` → HTTP 200; code=NEOINP000000 items=30
- `stock_detail_3` → HTTP 200; code=NEOINP000000 items=3
- `fu_stock_detail` → HTTP 200; code=NEOINP000000 items=4
- `market_status` → HTTP 200; code=NEOINP000000 items=4
- `intraday_vn30` → HTTP 200; code=NEOINP000000 items=-
- `vn30_universe` → HTTP 200; 30 symbols: ACB,BID,BSR,CTG,FPT,GAS,GVR,HDB,HPG,LPB,MBB,MCH,MSN,MWG,SAB,SHB,SSB,SSI,STB,TCB,TCX,VCB,VHM,VIB,VIC,VJC,VNM,VPB,VPL,VRE
- `futures` → HTTP 200; ['41I1GB000', '41I1GC000', '41I1H3000', '41I1H6000']

## WebSocket
- URL that worked: `wss://neoapi.vpbanks.com.vn/stock-stream/broker`
- auth status: None
- errors: ['wss://neoapi.vpbanks.com.vn/stock-stream/broker: TimeoutError: ', "ws://neoapi.vpbanks.com.vn/stock-stream/broker: InvalidURI: https://neoapi.vpbanks.com.vn/stock-stream/broker isn't a valid URI: scheme isn't ws or wss"]
