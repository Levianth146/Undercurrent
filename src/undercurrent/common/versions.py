"""Decoder / schema / module logic versions for fingerprints (cycle / cache)."""

from __future__ import annotations

# Bump when silver decode/mapping semantics change (invalidates accepted cache + ingest fp).
DECODER_SCHEMA_VERSION = "neo-decode-v1"

# Per-module logic versions — bump when analytics/sim outputs would change.
MODULE_LOGIC_VERSION = {
    "bars": "bars-v1",
    "A": "foreign-flow-v1",
    "B": "book-integrity-v6",
    "sim": "sim-execution-v1",
}
