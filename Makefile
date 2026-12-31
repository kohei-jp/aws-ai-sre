# 開発でよく使うコマンド。backend は uv、frontend は npm を使う。

.PHONY: setup hooks dev backend-dev frontend-dev lint format typecheck types check-types test test-hooks check

setup: hooks
	cd backend && uv sync
	cd frontend && npm install

# 公開してはいけない値を調べる pre-commit フックを有効にする。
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

# frontend の型を、backend の OpenAPI から生成する (D-11)。
GENERATE_TYPES = (cd backend && uv run python -c 'import json; from app.main import app; print(json.dumps(app.openapi()))') | (cd frontend && npx openapi-typescript)
TYPES_FILE = frontend/src/lib/api-types.gen.ts

types:
	$(GENERATE_TYPES) > $(TYPES_FILE)

# 生成した型が、backend とずれていないことを確かめる。
check-types:
	$(GENERATE_TYPES) | diff $(TYPES_FILE) -

test: test-hooks
	cd backend && uv run pytest
	cd frontend && npm test

test-hooks:
	python3 .githooks/test_check_public_safety.py

check: lint typecheck check-types test
