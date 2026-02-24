.PHONY: lint format test ruff-stage mypy-stage format-all

ruff-stage:
	ruff check . --output-format=concise

mypy-stage:
	mypy .

lint:
	make ruff-stage
	make mypy-stage

format:
	bash scripts/dev/ruff_format.sh

format-all:
	ruff format .

test:
	pytest .
