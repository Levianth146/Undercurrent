"""REPLAY of D marks later dates stale."""

from datetime import date

from undercurrent.risk.portfolio_ledger import (
    format_stale_replay_warning,
    stale_session_dates_after,
)


def test_stale_dates_after_d() -> None:
    d = date(2026, 11, 16)
    known = [date(2026, 11, 15), date(2026, 11, 16), date(2026, 11, 17), date(2026, 11, 18)]
    stale = stale_session_dates_after(session_date=d, known_dates=known)
    assert stale == [date(2026, 11, 17), date(2026, 11, 18)]
    msg = format_stale_replay_warning(stale)
    assert msg == "replay later dates: 2026-11-17, 2026-11-18"
    assert format_stale_replay_warning([]) is None
