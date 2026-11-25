"""F010/F010b — scrubbing + API-only domain drop."""

from __future__ import annotations

import undercurrent.common.sentry_setup as ss
from undercurrent.common.sentry_setup import (
    before_send,
    clear_secret_registry,
    register_secret,
    scrub_event_dict,
)


def setup_function() -> None:
    clear_secret_registry()
    ss._DROP_DOMAIN_ERRORS = False


def test_scrub_event_strips_token_account_authorization() -> None:
    event = {
        "message": "login failed token=abc account=0123456789",
        "request": {
            "url": "https://api.example/v1/sim?token=abc&account=0123456789",
            "query_string": "token=abc&account=0123456789",
            "headers": {
                "Authorization": "Bearer super-secret-jwt",
                "X-API-Key": "local-dev-key",
                "Content-Type": "application/json",
            },
        },
        "extra": {
            "access_token": "should-never-leave",
            "consumer_secret": "sekrit",
            "note": "ok",
            "total_amount": 100,  # substring 'token' in key must NOT redact
        },
        "breadcrumbs": {
            "values": [
                {
                    "message": "refresh_token=xyz",
                    "data": {
                        "url": "https://auth.example/token?refresh_token=xyz",
                        "password": "hunter2",
                    },
                }
            ]
        },
    }
    out = scrub_event_dict(event)
    blob = str(out)

    assert "token=abc" not in blob
    assert "abc" not in blob
    assert "0123456789" not in blob
    assert "super-secret-jwt" not in blob
    assert "should-never-leave" not in blob
    assert "sekrit" not in blob
    assert "hunter2" not in blob
    assert "xyz" not in blob
    assert out["extra"]["total_amount"] == 100  # exact key match only

    req = out["request"]
    assert "?" not in req["url"]
    assert req["query_string"] == "<REDACTED>"
    assert req["headers"]["Authorization"] == "<REDACTED>"
    assert req["headers"]["X-API-Key"] == "<REDACTED>"
    assert req["headers"]["Content-Type"] == "application/json"
    assert out["extra"]["access_token"] == "<REDACTED>"
    assert out["extra"]["note"] == "ok"


def test_scrub_json_and_repr_forms() -> None:
    msg = "payload {\"access_token\": \"sekret123\", 'password': 'hunter2'}"
    out = scrub_event_dict({"message": msg})
    blob = str(out)
    assert "sekret123" not in blob
    assert "hunter2" not in blob
    assert "<REDACTED>" in blob


def test_scrub_wss_url_with_token() -> None:
    msg = "up wss://neo.example/stream?token=abc&x=1 down"
    out = scrub_event_dict({"message": msg})
    assert "token=abc" not in str(out)
    assert "?" not in out["message"] or "token=" not in out["message"]
    assert "wss://neo.example/stream" in out["message"]


def test_registry_redacts_bare_account_number() -> None:
    register_secret("0123456789")
    out = scrub_event_dict({"message": "custody 0123456789 online"})
    assert "0123456789" not in out["message"]
    assert "<REDACTED>" in out["message"]


def test_collector_401_not_dropped() -> None:
    from fastapi import HTTPException

    ss._DROP_DOMAIN_ERRORS = False
    exc = HTTPException(status_code=401, detail="Unauthorized")
    event = {"message": "handshake 401"}
    out = before_send(event, {"exc_info": (type(exc), exc, None)})
    assert out is not None
    assert out["message"] == "handshake 401"


def test_api_drops_duplicate_pretrade_409() -> None:
    from fastapi import HTTPException

    ss._DROP_DOMAIN_ERRORS = True
    exc = HTTPException(status_code=409, detail={"error": "DUPLICATE_PRETRADE", "message": "dup"})
    assert before_send({"message": "should not send"}, {"exc_info": (type(exc), exc, None)}) is None


def test_api_drops_4xx_validation() -> None:
    from fastapi import HTTPException

    ss._DROP_DOMAIN_ERRORS = True
    exc = HTTPException(status_code=422, detail="as_of required")
    assert before_send({"message": "x"}, {"exc_info": (type(exc), exc, None)}) is None


def test_before_send_scrubs_when_kept() -> None:
    ss._DROP_DOMAIN_ERRORS = False
    event = {
        "message": "boom token=abc",
        "request": {
            "url": "https://x/y?token=abc",
            "headers": {"Authorization": "Bearer zzz"},
        },
    }
    out = before_send(event, {})
    assert out is not None
    assert "token=abc" not in str(out)
    assert "zzz" not in str(out)
    assert "?" not in out["request"]["url"]
