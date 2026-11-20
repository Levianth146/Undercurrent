from datetime import datetime, timedelta

from undercurrent.common.clock import HCM
from undercurrent.providers.neo.auth import ProviderSession


def test_should_refresh_before_expiry() -> None:
    sess = ProviderSession(
        access_token="tok",
        expires_at=datetime.now(tz=HCM) + timedelta(minutes=10),
        refresh_lead=timedelta(minutes=15),
        device_id="dev",
    )
    assert sess.should_refresh is True


def test_not_refresh_when_plenty_time() -> None:
    # Fixed weekend clock: session-aware schedule must not pull refresh into
    # a protected CONT window (test fails wall-clock during VN trading hours).
    now = datetime(2026, 11, 21, 10, 0, tzinfo=HCM)  # Saturday
    sess = ProviderSession(
        access_token="tok",
        expires_at=now + timedelta(hours=2),
        refresh_lead=timedelta(minutes=15),
        device_id="dev",
    )
    assert sess.should_refresh_at(now) is False
