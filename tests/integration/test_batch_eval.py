"""batch_eval CLI smoke — PRELIMINARY report + stable hash."""

from pathlib import Path

from undercurrent.execution.batch_eval import main


def test_batch_eval_writes_report(tmp_path: Path) -> None:
    out = tmp_path / "tca"
    main(["--dates", "2026-11-16", "--n", "10", "--seed", "42", "--out", str(out)])
    md = (out / "batch_accuracy.md").read_text(encoding="utf-8")
    assert "PRELIMINARY=True" in md
    assert "Open-loop" in md or "open-loop" in md.lower() or "Open-loop bias" in md
    assert "Công cụ phân tích học thuật" in md
    j1 = (out / "batch_accuracy.json").read_text(encoding="utf-8")
    main(["--dates", "2026-11-16", "--n", "10", "--seed", "42", "--out", str(out)])
    j2 = (out / "batch_accuracy.json").read_text(encoding="utf-8")
    assert j1 == j2
