from undercurrent.providers.neo.peek import encode_test_frame, peek_frame


def test_peek_symbol_success() -> None:
    raw = encode_test_frame(1, "HPG")
    r = peek_frame(raw)
    assert r.type_id == 1
    assert r.key == "HPG"
    assert r.error is None


def test_peek_null_key() -> None:
    raw = encode_test_frame(13, None)
    r = peek_frame(raw)
    assert r.type_id == 13
    assert r.key is None


def test_peek_failure_keeps_going() -> None:
    r = peek_frame(b"\xff\xff\xff")
    assert r.key is None
    assert r.error is not None


def test_peek_empty() -> None:
    r = peek_frame(b"")
    assert r.type_id is None
    assert r.error == "empty"
