from undercurrent.collector.main import load_type_id_map, topic_for_peek


def test_config_maps_raw_bytes() -> None:
    m = load_type_id_map("configs/neo_type_ids.yaml")
    assert m[0x03] == "stockInfo"
    assert m[0x02] == "marketInfo"
    assert m[0x0A] == "indexMinute"
    assert m[0x1A] == "marketSession"


def test_known_type_id_market_session() -> None:
    m = load_type_id_map("configs/neo_type_ids.yaml")
    assert topic_for_peek(0x1A, None, m, None) == "marketSession"
    assert topic_for_peek(0x03, "HPG", m, {"HPG"}) == "stockInfo"
    assert topic_for_peek(0x0A, "VNINDEX", m, None) == "indexMinute"


def test_unknown_type_id_uses_type_raw_hex() -> None:
    m = {0x1A: "marketSession"}
    assert topic_for_peek(0x99, "HPG", m, {"HPG"}) == "type_raw_99"


def test_no_type_id_falls_back_unknown() -> None:
    assert topic_for_peek(None, "HPG", {0x1A: "marketSession"}, {"HPG"}) == "type_unknown"
