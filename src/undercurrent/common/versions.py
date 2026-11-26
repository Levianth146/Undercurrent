"""Decoder / schema / module logic versions for fingerprints (cycle / cache)."""

from __future__ import annotations

# Bump when silver decode/mapping semantics change (invalidates accepted cache + ingest fp).
DECODER_SCHEMA_VERSION = "neo-decode-v1"

# Per-module logic versions — bump when analytics/sim outputs would change.
MODULE_LOGIC_VERSION = {
    "bars": "bars-v1",
    "A": "foreign-flow-v5",
    "B": "book-integrity-v7",
    # v2: forecast band (pretrade impact_bps) inside the hashed TCA payload (0275973)
    "sim": "sim-execution-v2",
}
