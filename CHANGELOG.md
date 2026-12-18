# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Original November 2026 MSitAE CSV snapshot and a monthly data storage convention.
- Machine-readable column, provenance, timing and aggregation metadata, with
  dataset consistency tests and guidance for adding future months.
- Python 3.13 FastAPI application with typed Pydantic demonstration responses.
- Deterministic `GET /api/v1/demo/indicator`, Swagger UI and OpenAPI definition.
- Endpoint and generated API contract tests using pytest.
- Poetry dependency management and reproducible lockfile.
- Ruff, mypy, pylint and Bandit configuration.
- Makefile development commands and a non-root Podman container.
- Setup, contribution, release and security guidance.
