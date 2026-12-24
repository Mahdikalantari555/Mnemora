.PHONY: install dev test lint run ui benchmark

install:
	python -m pip install -e .

dev:
	python -m pip install -e '.[dev,mcp,onnx]'

test:
	python -m unittest discover -s tests -v

lint:
	ruff check mnemora tests scripts
	ruff format --check mnemora tests scripts
	mypy mnemora --ignore-missing-imports

run:
	python -m mnemora serve

ui:
	python -m mnemora ui

benchmark:
	python -m scripts.benchmark --output docs/benchmarks/offline-core.json
