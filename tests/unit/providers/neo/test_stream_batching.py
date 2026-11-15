from undercurrent.providers.neo.stream import (
    batch_symbols,
    build_stock_info_batches,
    subscribe_message,
)


def test_batch_default_ten() -> None:
    syms = [f"S{i:02d}" for i in range(30)]
    batches = batch_symbols(syms, 10)
    assert len(batches) == 3
    assert all(len(b) <= 10 for b in batches)


def test_subscribe_message_shape() -> None:
    import json

    msg = json.loads(subscribe_message("stockInfo", ["HPG", "VPB"]))
    assert msg["type"] == "sub"
    assert msg["channel"] == "stockInfo"
    assert msg["listId"] == ["HPG", "VPB"]


def test_build_includes_futures() -> None:
    batches = build_stock_info_batches(["A", "B"], ["41I1GB000"], 10)
    assert batches == [["A", "B", "41I1GB000"]]
