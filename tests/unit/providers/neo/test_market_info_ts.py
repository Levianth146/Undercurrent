"""Review fix #6: marketInfo exchange_ts = dateString + indexTime (HCM)."""

from __future__ import annotations

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from undercurrent.providers.neo.mapper import compose_market_info_exchange_ts, map_market_info

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def test_market_info_exchange_ts_when_both_present() -> None:
    recv = datetime(2026, 11, 16, 2, 14, 50, tzinfo=UTC)
    fields = {
        "dateString": "2026-11-16",
        "indexTime": "09:14:50",
        "indexCode": "VN30",
        "indexValue": "1844.13",
        "indexChange": -0.7799999713897705,
        "indexPercentChange": -0.03999999910593033,
    }
    ex_ts, src = compose_market_info_exchange_ts(fields, recv_ts=recv)
    assert src == "EXCHANGE"
    assert ex_ts == datetime(2026, 11, 16, 9, 14, 50, tzinfo=HCM)

    snap = map_market_info(fields, recv_ts=recv, raw=b"z", bronze_ref="t:1")
    assert snap.ts_source == "EXCHANGE"
    assert snap.exchange_ts == ex_ts


def test_market_info_recv_when_missing_parts() -> None:
    recv = datetime(2026, 11, 16, 2, 14, 50, tzinfo=UTC)
    ex_ts, src = compose_market_info_exchange_ts(
        {"dateString": "2026-11-16"}, recv_ts=recv
    )
    assert src == "RECV"
    assert ex_ts == recv
    ex_ts2, src2 = compose_market_info_exchange_ts(
        {"indexTime": "09:14:50"}, recv_ts=recv
    )
    assert src2 == "RECV"
    assert ex_ts2 == recv
