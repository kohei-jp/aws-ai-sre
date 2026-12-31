# 開発でよく使うコマンド。backend は uv、frontend は npm を使う。

.PHONY: setup hooks dev backend-dev frontend-dev dev-emulator emulator-down lint format typecheck types check-types test test-hooks check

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

# ローカルの AWS Emulator の DynamoDB を使って起動する (D-40)。
# 手元の認証情報と接続先の設定を外し、実際の AWS に接続しないようにする。
EMULATOR_FILES = $(HOME)/.aws/emulator/9297
EMULATOR_ENV = env -u AWS_PROFILE -u AWS_DEFAULT_PROFILE -u AWS_ACCESS_KEY_ID \
	-u AWS_SECRET_ACCESS_KEY -u AWS_SESSION_TOKEN \
	-u AWS_ENDPOINT_URL_DYNAMODB -u AWS_IGNORE_CONFIGURED_ENDPOINT_URLS \
	AWS_ENDPOINT_URL=https://127.0.0.1:9297 \
	AWS_SHARED_CREDENTIALS_FILE="$(EMULATOR_FILES)/emulator_credentials" \
	AWS_CONFIG_FILE="$(EMULATOR_FILES)/config" \
	AWS_CA_BUNDLE="$(EMULATOR_FILES)/ca.pem" \
	AWS_EC2_METADATA_DISABLED=true AWS_REGION=ap-northeast-1 \
	AISRE_DATA_SOURCE=dynamodb AISRE_INCIDENTS_TABLE_NAME=aisre-incidents-local
EMULATOR_COMPOSE = docker compose -f infra/emulator/compose.yaml

ifeq ($(shell uname),Linux)
export EMULATOR_USER := $(shell id -u):$(shell id -g)
endif

dev-emulator:
	mkdir -p "$(HOME)/.aws/emulator"
	$(EMULATOR_COMPOSE) up --detach --wait
	cd backend && $(EMULATOR_ENV) uv run python -m scripts.seed_emulator
	$(EMULATOR_ENV) $(MAKE) dev

emulator-down:
	$(EMULATOR_COMPOSE) down

lint:
	cd backend && uv run ruff check . && uv run ruff format --check .
	cd frontend && npm run lint

format:
	cd backend && uv run ruff check --fix . && uv run ruff format .
	cd frontend && npm run format

typecheck:
	cd backend && uv run mypy app scripts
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
