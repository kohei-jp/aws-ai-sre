# Common development commands. Backend uses uv, frontend uses npm.
# Targets become usable once backend/ and frontend/ are added in Step 1.

.PHONY: setup dev backend-dev frontend-dev lint format typecheck test check

setup:
	cd backend && uv sync
	cd frontend && npm install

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

test:
	cd backend && uv run pytest

check: lint typecheck test
