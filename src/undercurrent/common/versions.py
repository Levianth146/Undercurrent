"""Decoder / schema / module logic versions for fingerprints (cycle / cache)."""

from __future__ import annotations

# Bump when silver decode/mapping semantics change (invalidates accepted cache + ingest fp).
DECODER_SCHEMA_VERSION = "neo-decode-v1"

# Per-module logic versions — bump when analytics/sim outputs would change.
MODULE_LOGIC_VERSION = {
    # v2: cumulative counters are monotone series (FORMULAS §0.4a): a short dip is not a
    # reset, recoveries are not counted twice, lunch publications are booked.
    "bars": "bars-v2",
    # v6: foreign room and futures context are as of each bar (no whole-day values),
    # futures context counts one bar resolution only.
    "A": "foreign-flow-v6",
    "B": "book-integrity-v7",
    # v2: forecast band (pretrade impact_bps) inside the hashed TCA payload (0275973)
    "sim": "sim-execution-v2",
}
