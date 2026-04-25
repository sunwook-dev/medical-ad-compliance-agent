.PHONY: help install sync fmt lint type test run dev web-install web-dev docker-up docker-up-all docker-down docker-logs fetch-laws demo fly-api fly-web clean

PY := uv run
APP := apps.api.main:app

help:  ## Show this help.
	@awk 'BEGIN{FS=":.*##"; printf "\nmedmkt make targets\n\n"} /^[a-zA-Z_-]+:.*##/{printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

install:  ## Create a uv-managed venv and install the project (+ dev extras).
	uv venv
	uv pip install -e ".[dev,eval]"

sync:  ## Sync the venv to pyproject.toml exactly.
	uv pip install -e ".[dev,eval]" --refresh

fmt:  ## Format and autofix.
	$(PY) ruff format .
	$(PY) ruff check --fix .

lint:  ## Lint only (no write).
	$(PY) ruff check .

type:  ## Type check.
	$(PY) mypy src

test:  ## Run tests.
	$(PY) pytest

run:  ## Run the FastAPI server (local).
	$(PY) uvicorn $(APP) --host 0.0.0.0 --port 8000

dev:  ## Run FastAPI with auto-reload.
	$(PY) uvicorn $(APP) --host 0.0.0.0 --port 8000 --reload

fetch-laws:  ## Download target statutes from law.go.kr.
	$(PY) medmkt fetch-laws

info:  ## Show runtime settings (handy on a fresh laptop).
	$(PY) medmkt info

web-install:  ## Install Next.js web UI dependencies.
	cd apps/web && npm install

web-dev:  ## Start Next.js dev server on :3000 (requires FastAPI on :8000).
	cd apps/web && npm run dev

docker-up:  ## Start API + Qdrant containers.
	docker compose up -d --build

docker-up-all:  ## Start API + Qdrant + Ollama containers.
	docker compose --profile with-ollama up -d --build

docker-down:  ## Stop all containers.
	docker compose down

docker-logs:  ## Follow container logs.
	docker compose logs -f

portfolio:  ## Generate docs/portfolio.html from Marp markdown.
	$(PY) python scripts/marp_to_html.py docs/portfolio.md docs/portfolio.html

demo:  ## Start all services and print demo inputs (requires Docker).
	bash scripts/demo.sh

fly-api:  ## Deploy API to Fly.io (requires flyctl).
	fly deploy --config infra/fly.toml

fly-web:  ## Deploy Web UI to Fly.io (requires flyctl).
	fly deploy --config infra/fly-web.toml

clean:  ## Remove caches and build artefacts.
	rm -rf .pytest_cache .mypy_cache .ruff_cache .coverage htmlcov build dist *.egg-info
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
