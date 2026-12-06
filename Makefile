.PHONY: install
install:
	@uv sync
	@uv run pre-commit install

.PHONY: run
run:
	@uv run uvicorn payment_gateway.main:create_app --factory --reload --host 0.0.0.0 --port 8000

.PHONY: test
test:
	@uv run pytest -vv

.PHONY: test-e2e
test-e2e:
	@uv run pytest -vv -m e2e

# Starts the Docker stack, waits for the API, runs the e2e tests and always tears the stack down.
.PHONY: e2e
e2e:
	@docker compose up -d --build
	@until curl -sf http://localhost:8000/ >/dev/null; do sleep 1; done
	@uv run pytest -vv -m e2e; status=$$?; docker compose down; exit $$status

.PHONY: lint
lint:
	@uv run ruff check
	@uv run ruff format --check
	@uv run mypy

.PHONY: format
format:
	@uv run ruff check --fix
	@uv run ruff format

.PHONY: check
check: lint test

.PHONY: up
up:
	@docker compose up --build

.PHONY: down
down:
	@docker compose down

.PHONY: logs
logs:
	@docker compose logs -f
