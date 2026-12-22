.PHONY: build up down logs migrate update image publish up-local logs-local up-external logs-external

IMAGE ?= docker.io/your-dockerhub-user/speech-analyzer
VERSION ?= $(shell git describe --tags --always --dirty)

build:
	docker-compose build

image:
	docker buildx build --platform linux/amd64 \
		--build-arg APP_VERSION=$(VERSION) \
		--build-arg GIT_REVISION=$(shell git rev-parse --short HEAD) \
		-t $(IMAGE):$(VERSION) -t $(IMAGE):latest --load .

publish:
	docker buildx build --platform linux/amd64 \
		--build-arg APP_VERSION=$(VERSION) \
		--build-arg GIT_REVISION=$(shell git rev-parse --short HEAD) \
		-t $(IMAGE):$(VERSION) -t $(IMAGE):latest --push .

up-local:
	docker compose -f deploy/local/docker-compose.yml up -d

logs-local:
	docker compose -f deploy/local/docker-compose.yml logs -f speech-analyzer

up-external:
	docker compose -f deploy/external/docker-compose.yml up -d

logs-external:
	docker compose -f deploy/external/docker-compose.yml logs -f speech-analyzer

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