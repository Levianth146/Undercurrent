"""API key redaction in structlog processor."""

from __future__ import annotations

from undercurrent.common.logging import redact_processor


def test_redacts_api_key_fields() -> None:
    out = redact_processor(None, "info", {"x-api-key": "secret", "uc_api_key": "x", "ok": 1})
    assert out["x-api-key"] == "<REDACTED>"
    assert out["uc_api_key"] == "<REDACTED>"
    assert out["ok"] == 1
