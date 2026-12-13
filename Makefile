.PHONY: build up down logs migrate update

build:
	docker-compose build

up:
	docker-compose up -d

down:
	docker-compose down

logs:
	docker-compose logs -f web

migrate:
	docker-compose exec web alembic upgrade head

update: down build up migrate

calls-up:
	docker compose up -d db web

calls-logs:
	docker compose logs -f web

calls-migrate:
	docker compose exec web alembic -c calls_alembic.ini upgrade head

calls-cli:
	docker compose exec web python -m calls_web.cli --help

ui-install:
	cd frontend && npm ci

ui-dev:
	cd frontend && npm run dev

ui-build:
	cd frontend && npm run build