.PHONY: setup lint test gate
setup:  ## Install Python packages, including local models support
	uv sync --all-packages --all-extras
lint:
	uv run ruff check . && uv run ruff format --check .
test:
	uv run pytest -m "not models"
