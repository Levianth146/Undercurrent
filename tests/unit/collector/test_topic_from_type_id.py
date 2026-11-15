from undercurrent.collector.main import topic_for_peek


def test_known_type_id_market_session() -> None:
    assert topic_for_peek(13, None, {13: "marketSession"}, None) == "marketSession"


def test_unknown_type_id_uses_typeN() -> None:
    assert topic_for_peek(99, "HPG", {13: "marketSession"}, {"HPG"}) == "type99"


def test_no_type_id_falls_back_unknown() -> None:
    assert topic_for_peek(None, "HPG", {13: "marketSession"}, {"HPG"}) == "type_unknown"
