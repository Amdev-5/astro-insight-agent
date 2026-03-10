.PHONY: run ingest test eval setup docker-up docker-down lint clean

setup:
	pip install -r requirements.txt
	cp -n .env.example .env || true

run:
	uvicorn src.astro.main:app --reload --port 8000

ingest:
	python -m src.astro.ingest

test:
	pytest tests/ -v --tb=short

eval:
	pytest tests/eval/ -v --tb=short

docker-up:
	docker-compose up --build

docker-down:
	docker-compose down

lint:
	ruff check src/ tests/ || true

clean:
	rm -rf chroma_data/ sessions.db __pycache__ .pytest_cache
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
