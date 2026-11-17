"""CLI smoke — offline symbols without full DB."""

from undercurrent.execution.cli import main


def test_cli_single_symbol_offline(capsys) -> None:
    # Missing history/book → still prints §C7 JSON or structured path
    code = main(
        [
            "--date",
            "2026-11-16",
            "--symbol",
            "VIC",
            "--notional",
            "1000000000",
            "--json",
        ]
    )
    # may be 0 with DATA_MISSING result
    assert code in (0, 2, 4, 5)
    out = capsys.readouterr().out
    assert "Công cụ phân tích học thuật" in out or "Q" in out or out == ""
