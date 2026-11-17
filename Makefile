.PHONY: lint test collector health demo ssi-backfill dq-report ingest replay foreign-report book-report book-inspect pretrade batch-eval

DATE ?=
SPEED ?= 0
BRONZE_ROOT ?= ./bronze
NOTIONAL ?= 10000000000
SYMBOL ?=
RECORD ?=
DATES ?=
N ?= 100
SEED ?= 42


lint:
	uv run ruff check src tests
	uv run mypy src/undercurrent

test:
	uv run pytest -q

collector:
	uv run python -m undercurrent.collector.main

health:
	uv run python -m undercurrent.collector.health_cli

ssi-backfill:
	uv run python -m undercurrent.collector.ssi_backfill

ingest:
	uv run python -m undercurrent.store.ingest --date $(DATE) --bronze-root $(BRONZE_ROOT)

# F003: REPLAY engine (bars on). SPEED: 0=as-fast, 1=realtime, 10=10x.
replay:
	uv run python -m undercurrent.engine.main --mode REPLAY --date $(DATE) --speed $(SPEED) --bronze-root $(BRONZE_ROOT)

dq-report:
	uv run python -m undercurrent.dq.report --date $(DATE)

foreign-report:
	uv run python -m undercurrent.analytics.foreign_report --date $(DATE)

book-report:
	uv run python -m undercurrent.analytics.book_report --date $(DATE)

book-inspect:
	uv run python -m undercurrent.analytics.book_inspect --date $(DATE) --event-id $(EVENT_ID)

pretrade:
	uv run python -m undercurrent.execution.cli --date $(DATE) --notional $(NOTIONAL) $(if $(SYMBOL),--symbol $(SYMBOL),) $(if $(RECORD),--record,)

batch-eval:
	uv run python -m undercurrent.execution.batch_eval --dates $(DATES) --n $(N) --seed $(SEED) --bronze-root $(BRONZE_ROOT)

