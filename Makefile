.PHONY: help install fmt lint type test coverage check run clean

PY := .venv/bin/python
VPY := .venv

help:  ## Show available targets
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | sed 's/:.*##/\t/' | column -t

install:  ## Create the venv (Python 3.12) and install runtime + dev dependencies
	uv venv --python /usr/bin/python3.12 $(VPY)
	uv pip install --python $(PY) -e ".[dev]"

fmt:  ## Format code
	$(VPY)/bin/ruff format src main.py tests tools
	$(VPY)/bin/ruff check --fix src main.py tests tools

lint:  ## Lint without modifying files
	$(VPY)/bin/ruff check src main.py tests tools
	$(VPY)/bin/ruff format --check src main.py tests tools

type:  ## Static type check
	$(VPY)/bin/mypy

test:  ## Run the test suite
	$(PY) -m pytest

coverage:  ## Test suite with coverage report
	$(PY) -m pytest --cov=src --cov-report=term-missing

check: lint type test  ## Everything CI runs

run:  ## Run the bot in the foreground (needs .env)
	$(PY) main.py

clean:  ## Remove caches and build artifacts
	rm -rf .pytest_cache .mypy_cache .ruff_cache htmlcov coverage.xml
	find . -name '__pycache__' -type d -prune -exec rm -rf {} +
