.PHONY: setup lint test gate api api-fake web dev
setup:  ## Install Python packages, including local models support, and web packages
	uv sync --all-packages --all-extras
	cd web && npm ci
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
web:  ## Start the web interface on http://127.0.0.1:3000
	cd web && npm run dev
dev:  ## Start the API and the web interface
	$(MAKE) -j2 api web
