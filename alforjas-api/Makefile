.DEFAULT_GOAL := help
export DATABASE_URL ?= postgresql+asyncpg://alforjas:alforjas@localhost:5432/alforjas

help: ## Muestra esta ayuda
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  \033[1m%-12s\033[0m %s\n", $$1, $$2}'

install: ## Instala dependencias (incluidas las de desarrollo)
	uv sync

db: ## Levanta solo Postgres en Docker, accesible en localhost:5432
	docker run -d --name alforjas-db -p 5432:5432 \
	  -e POSTGRES_USER=alforjas -e POSTGRES_PASSWORD=alforjas -e POSTGRES_DB=alforjas pgvector/pgvector:pg17
	@sleep 3 && docker exec alforjas-db createdb -U alforjas alforjas_test || true

model: ## Descarga el modelo de embeddings (~125 MB) en ./models
	uv run python scripts/download_model.py models

eval: ## Mide la calidad de la búsqueda con el modelo real (necesita `make model`)
	uv run python evals/search_eval.py

migrate: ## Aplica las migraciones
	uv run alembic upgrade head

migration: ## Crea una migración a partir de los modelos: make migration m="añade campo x"
	uv run alembic revision --autogenerate -m "$(m)"

dev: ## API con recarga automática en http://localhost:8000 (docs en /api/docs)
	DEBUG=true COOKIE_SECURE=false LOG_JSON=false uv run uvicorn alforjas.main:app --reload

fmt: ## Formatea y ordena imports
	uv run ruff format . && uv run ruff check --fix .

lint: ## Estilo y errores comunes
	uv run ruff check . && uv run ruff format --check .

types: ## Tipos estáticos (mypy estricto)
	uv run mypy src

test: ## Tests (necesita Postgres en TEST_DATABASE_URL)
	uv run pytest

check: lint types test ## Todo lo anterior: tiene que pasar antes de cada commit

.PHONY: help install db model eval migrate migration dev fmt lint types test check
