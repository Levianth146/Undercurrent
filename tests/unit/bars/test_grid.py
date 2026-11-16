"""CONT grid enumeration (HCM; lunch gap; AM/PM slots)."""

from __future__ import annotations

from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from undercurrent.bars.grid import cont_bar_ends, slot_of

HCM = ZoneInfo("Asia/Ho_Chi_Minh")
DAY = date(2026, 11, 16)


def test_cont_15s_has_lunch_gap() -> None:
    ends = cont_bar_ends(DAY, bar_sec=15, market="HOSE")
    assert ends
    # No bar end in (11:30, 13:00]
    for e in ends:
        local = e.astimezone(HCM).time()
        assert not (time(11, 30) < local <= time(13, 0))
    # First AM end after 09:15
    assert ends[0].astimezone(HCM).time() == time(9, 15, 15)
    # First PM end after 13:00
    pm = [e for e in ends if e.astimezone(HCM).time() > time(13, 0)]
    assert pm[0].astimezone(HCM).time() == time(13, 0, 15)


def test_slot_am_pm() -> None:
    # 09:15 → slot 0; 09:16 → 1; 13:00 → 135
    t0 = datetime(2026, 11, 16, 9, 15, tzinfo=HCM)
    t1 = datetime(2026, 11, 16, 9, 16, tzinfo=HCM)
    t_pm = datetime(2026, 11, 16, 13, 0, tzinfo=HCM)
    assert slot_of(t0, market="HOSE") == 0
    assert slot_of(t1, market="HOSE") == 1
    assert slot_of(t_pm, market="HOSE") == 135
