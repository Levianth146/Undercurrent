.PHONY: lint test collector health demo ssi-backfill dq-report ingest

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

dq-report:
	uv run python -m undercurrent.dq.report --date $(DATE)
