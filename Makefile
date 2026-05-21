.PHONY: help up down build logs migrate test test-unit test-integration lint fmt clean psql shell

help:
	@echo "dokubase — semantic knowledge base search API"
	@echo ""
	@echo "  make up              Build and start all services"
	@echo "  make down            Stop everything"
	@echo "  make build           Rebuild images"
	@echo "  make logs            Tail all service logs"
	@echo "  make migrate         Run Alembic migrations"
	@echo "  make test            Run full test suite (needs Docker)"
	@echo "  make test-unit       Run unit tests only (no Docker)"
	@echo "  make test-integration Run integration tests (needs Docker)"
	@echo "  make lint            Run ruff linter"
	@echo "  make fmt             Format with ruff"
	@echo "  make clean           Remove containers, volumes, images"
	@echo "  make psql            Open psql against dokubase DB"
	@echo "  make shell           Open bash in the API container"

up:
	docker compose --env-file .env up --build -d
	@echo ""
	@echo "API docs: http://localhost:8000/docs"

down:
	docker compose down

build:
	docker compose build

logs:
	docker compose logs -f --tail=100

migrate:
	docker compose exec api alembic upgrade head

test:
	docker compose exec api pytest -v --tb=short tests/

test-unit:
	python -m pytest tests/unit/ -v --tb=short

test-integration:
	docker compose exec api pytest -v --tb=short tests/integration/

lint:
	ruff check dokubase tests

fmt:
	ruff format dokubase tests
	ruff check --fix dokubase tests

clean:
	docker compose down -v --rmi local

psql:
	docker compose exec db psql -U dokubase -d dokubase

shell:
	docker compose exec api bash
