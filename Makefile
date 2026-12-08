# EY Digital Co-worker - developer commands. Run `make help`.
SHELL := /bin/bash
UV ?= uv
NPM_CACHE ?=
PY := $(UV) run

.PHONY: help setup env migrate toolchain api worker web run sandbox-lock test test-fast lint \
        typecheck contracts scenario scenarios evaluate clean

help:  ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-15s %s\n", $$1, $$2}'

setup:  ## Install Python and web dependencies
	$(UV) sync
	cd apps/web && npm install $(if $(NPM_CACHE),--cache $(NPM_CACHE),)

env:  ## Create .env with a generated JWT secret (keeps an existing .env)
	@test -f .env || (cp .env.example .env && \
	  sed -i.bak "s|^COWORKER_JWT_SECRET=.*|COWORKER_JWT_SECRET=$$(python3 -c 'import secrets;print(secrets.token_urlsafe(48))')|" .env && \
	  rm -f .env.bak && echo "created .env")
	@test -f apps/web/.env.local || cp apps/web/.env.example apps/web/.env.local

migrate:  ## Apply database migrations
	set -a; source .env; set +a; $(PY) alembic -c apps/api/alembic.ini upgrade head

api:  ## Run the API on :8000
	$(PY) uvicorn coworker_api.main:create_app --factory --port 8000 --reload

worker:  ## Run the orchestration worker
	$(PY) python -m coworker_orchestrator.worker

web:  ## Run the web workspace on :3000
	cd apps/web && npm run dev

toolchain:  ## Install the local build/test toolchain (pinned Python venv + frontend packages; no Docker)
	$(PY) python -m coworker_execution.toolchain

sandbox-lock:  ## Re-pin the sandbox dependency lock from requirements.in
	$(UV) pip compile --python-version 3.11 infra/toolchain/requirements.in \
	  -o infra/toolchain/requirements.lock --no-header

test:  ## Run all tests (sandbox tests skip if the toolchain is missing)
	$(PY) pytest

test-fast:  ## Run tests without the sandbox tests
	$(PY) pytest -m "not sandbox"

lint:  ## Lint Python sources
	$(PY) ruff check .

typecheck:  ## Type-check the web app
	cd apps/web && npx tsc --noEmit

contracts:  ## Export JSON Schemas for all contracts
	$(PY) python scripts/export_contracts.py

scenario:  ## Regenerate the test-fixture scenario responses
	$(PY) python tests/fixtures/scenario/author_scenario.py

evaluate:  ## Run the capability evaluation harness
	$(PY) python scripts/run_evaluations.py

scenarios:  ## Regenerate the recorded sample builds in demo-library/ from their specs
	$(PY) python demo-library/builder.py

clean:  ## Remove local runtime data (object store, repositories, workspaces)
	rm -rf var
