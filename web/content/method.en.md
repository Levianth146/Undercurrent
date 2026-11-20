# Method & limits

Academic analysis tool, not investment advice.

## Formulas
See `docs/FORMULAS.md` — Module A (ΔNFV, z, CUSUM), B (pull/wall/sweep, 3 levels), C (L1–L3 walk, √ impact, limit gate).

## Data sources
- **NEO**: primary for analytics, alerts, risk, execution figures.
- **SSI**: history `ref.daily_bar`, reference, reconciliation (F010 out of console scope).

## Known limits
- Order book is a 3-level snapshot only; no iceberg / individual order visibility.
- Open-loop bias: simulation does not feed back into the market book.
- No real orders; simulated orders only.
