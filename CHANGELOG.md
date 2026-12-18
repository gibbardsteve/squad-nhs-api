# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Typed monthly dataset catalog, national summary and filtered/paginated
  organisation endpoints, with generated Swagger/OpenAPI contracts.
- Replaceable byte-storage protocol, repository-local default and absolute data
  directory override for deployment and future GCP adapters.
- Runtime metadata/CSV validation, explicit logged storage/data failures and
  focused endpoint, contract, adapter and malformed-data tests.
- Published CSV snapshots in the Podman image and read-only mount guidance.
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
