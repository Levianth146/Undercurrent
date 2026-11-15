from __future__ import annotations

import sys


def test_collector_main_does_not_load_ssi_sdk() -> None:
    sys.modules.pop("ssi_sdk", None)
    import undercurrent.collector.main  # noqa: F401

    assert "ssi_sdk" not in sys.modules
