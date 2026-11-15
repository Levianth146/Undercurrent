.PHONY: lint test collector health demo ssi-backfill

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
