.PHONY: setup lint test gate api api-fake
setup:  ## Install Python packages, including local models support
	uv sync --all-packages --all-extras
lint:
	uv run ruff check . && uv run ruff format --check .
test:
	uv run pytest -m "not models"
api:  ## Start the API on 127.0.0.1
	uv run python -m dub_api
api-fake:  ## Start the API with tone-generating engines instead of models
	uv run python scripts/fake_recordings.py
	DUB_CONFIG=pipeline/config/fake.yaml DUB_DATA_DIR=data/fake/app \
	DUB_CONSENT_STATEMENT="오늘은 정말 좋은 날입니다." uv run python -m dub_api
