"""batch_eval CLI — real sampling + report naming + stable hash."""

from pathlib import Path

import pytest

from undercurrent.execution.batch_eval import main


@pytest.mark.slow
def test_batch_eval_writes_report(tmp_path: Path) -> None:
    bronze = Path("bronze")
    if not (bronze / "2026-11-16").is_dir():
        pytest.skip("bronze/2026-11-16 not present")
    out = tmp_path / "tca"
    main(
        [
            "--dates",
            "2026-11-16",
            "--n",
            "5",
            "--seed",
            "42",
            "--bronze-root",
            str(bronze),
            "--out",
            str(out),
        ]
    )
    stem = "batch_accuracy-2026-11-16-seed42"
    md_path = out / f"{stem}.md"
    js_path = out / f"{stem}.json"
    assert md_path.is_file(), list(out.iterdir())
    assert js_path.is_file()
    md = md_path.read_text(encoding="utf-8")
    assert "PRELIMINARY=True" in md
    assert "Open-loop" in md or "open-loop" in md.lower()
    assert "Công cụ phân tích học thuật" in md
    j1 = js_path.read_text(encoding="utf-8")
    assert '"orders"' in j1
    main(
        [
            "--dates",
            "2026-11-16",
            "--n",
            "5",
            "--seed",
            "42",
            "--bronze-root",
            str(bronze),
            "--out",
            str(out),
        ]
    )
    j2 = js_path.read_text(encoding="utf-8")
    assert j1 == j2
