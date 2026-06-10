.PHONY: help install dev up down logs migrate upgrade test test-domain lint fmt typecheck \
        worker-projections worker-saga rebuild graphify

help:
	@echo "LedgerLine — make targets"
	@echo "  install        Install runtime deps"
	@echo "  dev            Install dev deps"
	@echo "  up / down      docker-compose up/down"
	@echo "  logs           Tail compose logs"
	@echo "  migrate m=msg  Autogenerate a migration"
	@echo "  upgrade        Apply migrations"
	@echo "  test           Run the full test suite"
	@echo "  test-domain    Run only the pure domain tests (no infra)"
	@echo "  lint/fmt       ruff + black"
	@echo "  typecheck      mypy (strict on domain/)"
	@echo "  worker-*       Run a projection or saga worker"
	@echo "  rebuild p=name Rebuild a projection from the event store"
	@echo "  graphify       Build the knowledge graph"

install:
	pip install -r requirements.txt

dev:
	pip install -r requirements-dev.txt

up:
	docker compose up --build -d

down:
	docker compose down -v

logs:
	docker compose logs -f --tail=100

migrate:
	flask --app wsgi:app db migrate -m "$(m)"

upgrade:
	flask --app wsgi:app db upgrade

test:
	pytest

test-domain:
	pytest -m domain

lint:
	ruff check ledgerline tests

fmt:
	black ledgerline tests
	ruff check --fix ledgerline tests

typecheck:
	mypy ledgerline/domain

worker-projections:
	python -m ledgerline.interfaces.workers.projection_worker

worker-saga:
	python -m ledgerline.interfaces.workers.saga_worker

rebuild:
	flask --app wsgi:app projections:rebuild $(p)

graphify:
	graphify ./ledgerline
