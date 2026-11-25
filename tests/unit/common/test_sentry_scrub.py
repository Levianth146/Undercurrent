"""F010 — fake Sentry events must scrub tokens, accounts, Authorization."""

from __future__ import annotations

from undercurrent.common.sentry_setup import before_send, scrub_event_dict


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
    assert "abc" not in blob or "<REDACTED>" in blob
    assert "0123456789" not in blob
    assert "super-secret-jwt" not in blob
    assert "Bearer super-secret-jwt" not in blob
    assert "should-never-leave" not in blob
    assert "sekrit" not in blob
    assert "hunter2" not in blob
    assert "xyz" not in blob or out["breadcrumbs"]["values"][0]["data"]["url"].endswith("/token")

    req = out["request"]
    assert "?" not in req["url"]
    assert req["query_string"] == "<REDACTED>"
    assert req["headers"]["Authorization"] == "<REDACTED>"
    assert req["headers"]["X-API-Key"] == "<REDACTED>"
    assert req["headers"]["Content-Type"] == "application/json"
    assert out["extra"]["access_token"] == "<REDACTED>"
    assert out["extra"]["note"] == "ok"


def test_before_send_drops_duplicate_pretrade_409() -> None:
    from fastapi import HTTPException

    exc = HTTPException(status_code=409, detail={"error": "DUPLICATE_PRETRADE", "message": "dup"})
    event = {"message": "should not send"}
    assert before_send(event, {"exc_info": (type(exc), exc, None)}) is None


def test_before_send_drops_4xx_validation() -> None:
    from fastapi import HTTPException

    exc = HTTPException(status_code=422, detail="as_of required")
    assert before_send({"message": "x"}, {"exc_info": (type(exc), exc, None)}) is None


def test_before_send_scrubs_when_kept() -> None:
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
