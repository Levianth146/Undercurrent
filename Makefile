.PHONY: lint test collector health demo api api-dev ssi-backfill dq-report ingest replay foreign-report book-report book-inspect pretrade batch-eval test-slow test-web web-lint quick check check-full ruff-changed

DATE ?=
SPEED ?= 0
BRONZE_ROOT ?= ./bronze
NOTIONAL ?= 10000000000
SYMBOL ?=
RECORD ?=
DATES ?=
N ?= 100
SEED ?= 42
# xdist workers for make check (cap so total RSS ≤ 1.5 GB — measured ~4)
PYTEST_WORKERS ?= 4

lint:
	uv run ruff check src tests
	uv run mypy src/undercurrent
	@if [ -f web/package.json ]; then $(MAKE) web-lint; fi

# Changed Python files vs HEAD (tracked diffs + untracked).
ruff-changed:
	@files=$$({ git diff --name-only HEAD -- '*.py'; git ls-files --others --exclude-standard -- '*.py'; } | sort -u | tr '\n' ' '); \
	if [ -n "$$files" ]; then \
		echo "ruff check (changed): $$files"; \
		uv run ruff check $$files; \
	else \
		echo "ruff: no changed Python files"; \
	fi

web-lint:
	cd web && npm run typecheck && npm run check-i18n && npm run check-ui-strings

# Fast iteration loop (target < 60 s). Skills: none.
quick: ruff-changed
	uv run dmypy run -- src/undercurrent
	uv run pytest -q --testmon --testmon-forceselect -m "not slow and not e2e_web" -x
	@if [ -f web/package.json ]; then cd web && npm exec -- vitest run --changed; fi

# Full gate before saying a task is done. Report wall time.
# E2E runs only when web/ or src/undercurrent/api/ changed vs HEAD (plus untracked).
# Use `make check-full` before any F008/F009 commit (always runs e2e_web).
check:
	@echo "=== make check (HYPOTHESIS_PROFILE=ci, -n $(PYTEST_WORKERS)) ==="
	uv run ruff check src tests
	uv run mypy src/undercurrent
	HYPOTHESIS_PROFILE=ci uv run pytest -q -n $(PYTEST_WORKERS) --dist loadgroup \
		-m "not slow and not e2e_web"
	@if tracked=$$(git diff --name-only HEAD) && untracked=$$(git ls-files --others --exclude-standard); then \
		changed=$$(printf '%s\n%s\n' "$$tracked" "$$untracked"); \
		if printf '%s\n' "$$changed" | grep -Eq '^(web/|src/undercurrent/api/)'; then \
			run_e2e=1; why="web/api touched"; \
		else \
			run_e2e=0; \
		fi; \
	else \
		run_e2e=1; why="change detection failed — running e2e rather than skipping"; \
	fi; \
	if [ "$$run_e2e" = 1 ]; then \
		echo "=== e2e_web ($$why) ==="; \
		HYPOTHESIS_PROFILE=ci uv run pytest -q -m "e2e_web"; \
	else \
		echo "e2e_web skipped (no web/api change)"; \
	fi
	@if [ -f web/package.json ]; then $(MAKE) web-lint; cd web && npm test && npm run check-i18n; fi

check-full:
	@echo "=== make check-full (always includes e2e_web) ==="
	uv run ruff check src tests
	uv run mypy src/undercurrent
	HYPOTHESIS_PROFILE=ci uv run pytest -q -n $(PYTEST_WORKERS) --dist loadgroup \
		-m "not slow and not e2e_web"
	HYPOTHESIS_PROFILE=ci uv run pytest -q -m "e2e_web"
	@if [ -f web/package.json ]; then $(MAKE) web-lint; cd web && npm test && npm run check-i18n; fi

test:
	uv run pytest -q -m "not slow"

test-web:
	cd web && npm test && npm run check-i18n

test-slow:
	uv run pytest -q -m slow

api:
	uv run uvicorn undercurrent.api.main:app --host $${UC_API_HOST:-127.0.0.1} --port $${UC_API_PORT:-8000}

# Dev: auto-reload on changes under src/ (api + analytics + rest of package).
api-dev:
	uv run uvicorn undercurrent.api.main:app --host $${UC_API_HOST:-127.0.0.1} --port $${UC_API_PORT:-8000} --reload --reload-dir src

demo:
	docker compose up -d db
	@echo "DB up. Run engine REPLAY separately, then: make api"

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
