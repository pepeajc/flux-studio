# Punto de entrada único para personas y agentes. `make help` lista los comandos.
# `make check` es la verificación obligatoria antes de dar una tarea por terminada.

.DEFAULT_GOAL := help
.PHONY: help setup dev dev-backend dev-frontend test lint format check

FRONTEND := frontend
BACKEND := backend

help: ## Lista los comandos disponibles
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

setup: ## Instala dependencias de frontend y backend
	cd $(FRONTEND) && npm ci
	cd $(BACKEND) && uv sync

dev: ## Arranca backend (127.0.0.1:8000) y frontend (localhost:5173)
	./scripts/dev.sh

dev-backend: ## Arranca solo el backend
	cd $(BACKEND) && uv run python -m app

dev-frontend: ## Arranca solo el frontend
	cd $(FRONTEND) && npm run dev

test: ## Ejecuta los tests de backend y frontend
	cd $(BACKEND) && uv run pytest
	cd $(FRONTEND) && npm test

lint: ## Lint y tipos sin modificar archivos
	cd $(BACKEND) && uv run ruff check . && uv run ruff format --check . && uv run mypy app tests
	cd $(FRONTEND) && npm run lint:check && npm run format:check && npm run type-check

format: ## Formatea y aplica autofixes
	cd $(BACKEND) && uv run ruff check --fix . && uv run ruff format .
	cd $(FRONTEND) && npm run lint && npm run format

check: lint test ## Verificación completa (lint + tipos + tests)
	@echo "✔ make check OK"
