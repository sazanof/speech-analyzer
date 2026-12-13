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
	docker compose up -d db web calls-web

calls-logs:
	docker compose logs -f calls-web

calls-migrate:
	docker compose exec calls-web alembic -c calls_alembic.ini upgrade head

calls-cli:
	docker compose exec calls-web python -m calls_web.cli --help