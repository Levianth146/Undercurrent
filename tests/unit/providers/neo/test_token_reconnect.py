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
    sess = ProviderSession(
        access_token="tok",
        expires_at=datetime.now(tz=HCM) + timedelta(hours=2),
        refresh_lead=timedelta(minutes=15),
        device_id="dev",
    )
    assert sess.should_refresh is False
