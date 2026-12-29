.PHONY: dev setup demo golden lint test gate api api-fake
dev:  ## Start everything; the first run also downloads the models
	@./scripts/dev.sh
demo:  ## Download models and register the demo voices
	uv run python scripts/setup_demo.py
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
golden:  ## Measure quality on the golden samples and compare with the baseline
	uv run python -m dub_eval.golden --out eval/results/latest.json
	uv run python -m dub_eval.gate eval/results/latest.json eval/baselines/pipeline.json
gate:
	uv run python -m dub_eval.gate eval/results/latest.json eval/baselines/pipeline.json
