"""Batch pretrade report — sort order, Vietnamese md, stem naming."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from undercurrent.execution.impact import BookLevel, build_ev_profile
from undercurrent.execution.pretrade import (
    BookSnapshot,
    IntegrityContext,
    default_paths,
    load_fees,
    load_limits,
    pretrade,
)
from undercurrent.execution.pretrade_report import (
    DISCLAIMER,
    build_payload,
    render_markdown,
    report_stem,
    row_from_result,
    sort_rows,
    write_report,
)

HCM = ZoneInfo("Asia/Ho_Chi_Minh")


def _result(sym: str, notional: str = "10000000000"):
    lp, fp, _ = default_paths()
    ts = datetime(2026, 11, 16, 10, 30, tzinfo=HCM)
    book = BookSnapshot(
        exchange_ts=ts,
        recv_ts=ts,
        phase="CONT_AM",
        bids=(BookLevel(Decimal("100000"), 1000),),
        asks=(
            BookLevel(Decimal("100100"), 500),
            BookLevel(Decimal("100200"), 500),
            BookLevel(Decimal("100300"), 500),
        ),
        ceil_px=Decimal("110000"),
        floor_px=Decimal("90000"),
    )
    return pretrade(
        symbol=sym,
        side="BUY",
        notional_vnd=Decimal(notional),
        as_of=ts,
        book=book,
        adv20_vnd=Decimal("500000000000"),
        sigma_d=0.02,
        ev=build_ev_profile(
            prior_session_slot_vols={i: [1e5] for i in range(10)},
            n_prior_sessions=5,
            adv20_shares=5e6,
        ),
        integrity=IntegrityContext(available=True),
        portfolio=None,
        limits=load_limits(lp),
        fees=load_fees(fp),
        universe=[sym],
    )


def test_report_stem() -> None:
    as_of = datetime(2026, 11, 16, 10, 30, tzinfo=HCM)
    assert (
        report_stem(
            session_date="2026-11-16",
            as_of=as_of,
            side="BUY",
            notional_vnd=Decimal("10000000000"),
        )
        == "2026-11-16-1030-BUY-10000000000"
    )


def test_sort_reject_first_then_participation_desc() -> None:
    rows = [
        {"symbol": "A", "overall": "PASS", "participation_pct": 9.0},
        {"symbol": "B", "overall": "REJECT", "participation_pct": 1.0},
        {"symbol": "C", "overall": "WARN", "participation_pct": 5.0},
        {"symbol": "D", "overall": "REJECT", "participation_pct": 8.0},
        {"symbol": "E", "overall": "WARN", "participation_pct": 7.0},
    ]
    ordered = [r["symbol"] for r in sort_rows(rows)]
    assert ordered == ["D", "B", "E", "C", "A"]


def test_row_and_markdown_write(tmp_path) -> None:
    from undercurrent.execution.pretrade_report import COST_VIS_COL, FOOTNOTE, IMPACT_COL

    r = _result("VIC")
    row = row_from_result(r, adv20_vnd=Decimal("500000000000"))
    assert row["symbol"] == "VIC"
    assert row["adv20_vnd_bn"] == 500.0
    assert row["participation_pct"] is not None
    assert row["pct_vis_pct"] is not None
    assert isinstance(row["cost_vnd"][0], str)
    assert "." not in row["cost_vnd"][0]
    for cell in row["non_pass_checks"]:
        assert "=" in cell and " vs " in cell
        if cell.startswith("ORDER_NOTIONAL_MAX="):
            assert "tỷ" in cell and "warn" in cell and "reject" in cell
        if cell.startswith("PARTICIPATION_ADV="):
            assert "%" in cell

    payload = build_payload(
        [row],
        session_date="2026-11-16",
        side="BUY",
        notional_vnd=Decimal("10000000000"),
        as_of=datetime(2026, 11, 16, 10, 30, tzinfo=HCM),
        data_as_of=r.data_as_of,
        config_hash=r.config_hash,
    )
    md = render_markdown(payload)
    assert DISCLAIMER in md
    assert "Ước lượng tác động trước giao dịch" in md
    assert "data_as_of" in md
    assert "config_hash" in md
    assert "VIC" in md
    assert "Tham gia %" in md
    assert COST_VIS_COL in md
    assert IMPACT_COL in md
    assert FOOTNOTE in md
    assert " %" in md  # pct_vis as percent

    stem = report_stem(
        session_date="2026-11-16",
        as_of=datetime(2026, 11, 16, 10, 30, tzinfo=HCM),
        side="BUY",
        notional_vnd="10000000000",
    )
    md_path, json_path = write_report(payload, out_dir=tmp_path, stem=stem)
    assert md_path.name == "2026-11-16-1030-BUY-10000000000.md"
    assert json_path.name == "2026-11-16-1030-BUY-10000000000.json"
    assert md_path.read_text(encoding="utf-8") == md
    body = json_path.read_text(encoding="utf-8")
    assert '"rows"' in body
    assert "VIC" in body


def test_check_cell_formatting() -> None:
    from undercurrent.execution.pretrade_report import _fmt_measured, _fmt_threshold

    assert _fmt_measured("ORDER_NOTIONAL_MAX", 10_000_000_000) == "10.00 tỷ"
    assert _fmt_measured("PARTICIPATION_ADV", 0.1317) == "13.17 %"
    assert _fmt_measured("LIQUIDITY_DAYS", 2.13865) == "2.14 ngày"
    assert (
        _fmt_threshold(
            "ORDER_NOTIONAL_MAX",
            {"warn": 5_000_000_000.0, "reject": 20_000_000_000.0},
        )
        == "warn 5.00 tỷ / reject 20.00 tỷ"
    )
    assert (
        _fmt_threshold("PARTICIPATION_ADV", {"warn": 0.05, "reject": 0.1})
        == "warn 5.00 % / reject 10.00 %"
    )
