POETRY ?= poetry
PODMAN ?= podman
IMAGE ?= squad-nhs-api:local

.PHONY: help install run test lint format check build podman-build podman-run

help:
	@printf '%s\n' \
		'Activate the dedicated conda environment before using these commands.' \
		'install       Install locked application and development dependencies' \
		'run           Run the development API on 127.0.0.1:8000' \
		'test          Run pytest' \
		'lint          Run Ruff, mypy, pylint and Bandit' \
		'format        Format Python code with Ruff' \
		'check         Check package metadata, run lint and tests' \
		'build         Build Python distribution artifacts' \
		'podman-build  Build the image with Podman' \
		'podman-run    Run the image on 127.0.0.1:8000 with Podman'

install:
	$(POETRY) install

run:
	$(POETRY) run uvicorn squad_nhs_api.app:app --reload --host 127.0.0.1 --port 8000

test:
	$(POETRY) run pytest

lint:
	$(POETRY) run ruff check src tests
	$(POETRY) run ruff format --check src tests
	$(POETRY) run mypy
	$(POETRY) run pylint src tests
	$(POETRY) run bandit -c pyproject.toml -r src

format:
	$(POETRY) run ruff format src tests

check:
	$(POETRY) check --lock --strict
	$(MAKE) lint
	$(MAKE) test

build:
	$(POETRY) build

podman-build:
	$(PODMAN) build -f Containerfile -t $(IMAGE) .

podman-run:
	$(PODMAN) run --rm -p 127.0.0.1:8000:8000 $(IMAGE)
