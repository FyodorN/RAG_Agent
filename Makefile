.PHONY: up down build install run test test-unit test-integration \
        lint format typecheck check eval

# ─── Docker ────────────────────────────────────────────────────────────────
up:
	docker-compose up --build

down:
	docker-compose down

build:
	docker-compose build

# ─── Локальная разработка (без Docker) ────────────────────────────────────
install:
	pip install -e ".[dev]"

run:
	uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# ─── Тесты ─────────────────────────────────────────────────────────────────
test:
	pytest tests/ -v

test-unit:
	pytest tests/unit/ -v

test-integration:
	pytest tests/integration/ -v

# ─── Качество кода ──────────────────────────────────────────────────────────
lint:
	ruff check app/ tests/ evals/

format:
	ruff format app/ tests/ evals/

typecheck:
	mypy app/

check: lint typecheck

# ─── Evals ─────────────────────────────────────────────────────────────────
# Прогон golden dataset (без API-ключа, детерминированный режим).
# Exit code: 0 = MVP-качество OK, 1 = critical-тесты провалились.
eval:
	python -m evals.run_evals

eval-verbose:
	python -m evals.run_evals --verbose

eval-fail-fast:
	python -m evals.run_evals --fail-fast

# ─── KB ────────────────────────────────────────────────────────────────────
ingest:
	@echo "scripts/ingest.py: запланировано на следующую итерацию"
	@echo "KB файлы монтируются напрямую из knowledge_base/raw/"