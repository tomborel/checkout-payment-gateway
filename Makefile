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
