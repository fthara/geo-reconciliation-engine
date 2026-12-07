export PROJ_NETWORK=OFF

.PHONY: setup test lint clean

setup:
	uv sync

test:
	PROJ_NETWORK=OFF uv run --offline pytest

lint:
	uv run --offline ruff check src tests

clean:
	rm -rf .pytest_cache .ruff_cache data/bronze/*.parquet data/silver/*.parquet data/gold/*.parquet