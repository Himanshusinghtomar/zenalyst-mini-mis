PYTHON ?= python3.12

.PHONY: test lint format-check check

test:
	PYTHONPATH=src $(PYTHON) -m unittest discover -s tests -v

lint:
	$(PYTHON) -m ruff check src tests scripts

format-check:
	$(PYTHON) -m ruff format --check src tests scripts

check: lint format-check test
