.PHONY: setup dev start start-project stop status verify lint test build seed docker-up docker-down docker-dev docker-prebuilt infra-up infra-down

# --- Native Local Development ---
setup:
	bash scripts/dev/setup.sh

start:
	bash scripts/start-project.sh

start-project:
	bash scripts/start-project.sh

stop:
	bash scripts/start-project.sh --stop

status:
	bash scripts/start-project.sh --status

dev:
	bash scripts/start-project.sh

seed:
	uv run python scripts/dev/seed.py --with-landmark

# --- Multi-Mode Docker Workflows ---
docker-up:
	docker compose up --build

docker-down:
	docker compose down

docker-dev:
	docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build

docker-prebuilt:
	docker compose -f docker-compose.prebuilt.yml up

infra-up:
	docker compose -f docker-compose.infra.yml up -d

infra-down:
	docker compose -f docker-compose.infra.yml down

# --- 4 Verification Gates ---
verify:
	bash scripts/dev/verify.sh

lint:
	uv run ruff check . && uv run ruff format --check .

test:
	uv run pytest && npm --prefix apps/web run test -- --run

build:
	npm --prefix apps/web run build
