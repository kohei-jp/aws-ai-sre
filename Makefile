# 開発でよく使うコマンド。backend は uv、frontend は npm を使う。
# frontend/ を追加するまで、frontend の処理は飛ばす。

HAS_FRONTEND := $(wildcard frontend/package.json)

.PHONY: setup hooks dev backend-dev frontend-dev lint format typecheck test test-hooks check

setup: hooks
	cd backend && uv sync
	$(if $(HAS_FRONTEND),cd frontend && npm install)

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
	$(if $(HAS_FRONTEND),cd frontend && npm run lint)

format:
	cd backend && uv run ruff check --fix . && uv run ruff format .
	$(if $(HAS_FRONTEND),cd frontend && npm run format)

typecheck:
	cd backend && uv run mypy app
	$(if $(HAS_FRONTEND),cd frontend && npm run typecheck)

test: test-hooks
	cd backend && uv run pytest

test-hooks:
	python3 .githooks/test_check_public_safety.py

check: lint typecheck test
