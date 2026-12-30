# Common development commands. Backend uses uv, frontend uses npm.
# Targets become usable once backend/ and frontend/ are added in Step 1.

.PHONY: setup hooks dev backend-dev frontend-dev lint format typecheck test test-hooks check

setup: hooks
	cd backend && uv sync
	cd frontend && npm install

# Enable the pre-commit check for public safety.
hooks:
	git config core.hooksPath .githooks

dev:
	$(MAKE) -j2 backend-dev frontend-dev

backend-dev:
	cd backend && uv run uvicorn app.main:app --reload --port 8000

frontend-dev:
	cd frontend && npm run dev

lint:
	cd backend && uv run ruff check . && uv run ruff format --check .
	cd frontend && npm run lint

format:
	cd backend && uv run ruff check --fix . && uv run ruff format .
	cd frontend && npm run format

typecheck:
	cd backend && uv run mypy app
	cd frontend && npm run typecheck

test: test-hooks
	cd backend && uv run pytest

test-hooks:
	python3 .githooks/test_check_public_safety.py

check: lint typecheck test
