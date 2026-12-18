# Contributing

This document describes the development workflow, coding standards, validation
requirements and pull request process for Squad NHS API.

## Prerequisites

- Python 3.13 in a dedicated conda environment
- Poetry 2.2.1
- Git and Make
- Podman (optional)

## Getting Started

### Clone the Repository

```sh
git clone https://github.com/gibbardsteve/squad-nhs-api.git
cd squad-nhs-api
```

### Install Dependencies

Follow the dedicated conda and Poetry setup in [README.md](README.md).
Do not modify shared or base environments. No pre-commit hooks are configured.

## Making a Change

### Create a Feature Branch

Branch from the latest `main` and use a short descriptive branch name.

### Implement Your Change

Keep Python fully typed and use Google-style module, class and function
docstrings. Reuse FastAPI and Pydantic patterns already in the application.
Add focused pytest cases for new or changed behavior, including API contracts.

### Run Validation

```sh
make check
make build
```

### Commit Your Changes

Use focused commits. Conventional Commit prefixes such as `feat(api):`,
`fix(api):`, `docs:` and `test(api):` are recommended.

## Pull Requests

Submit a focused change against `main`. Explain its motivation and checks
performed, include appropriate tests and update directly affected documentation.
Keep unrelated changes separate and obtain review before merging.

## Testing

Run `make test`. Tests use pytest and FastAPI's in-process client; the demonstration
requires no external service. No numeric coverage threshold is configured.

## Code Quality

Run `make lint` for Ruff, formatting, strict mypy, pylint and Bandit.
Use `make format` for formatting. Use `poetry add` for runtime packages and
`poetry add --group dev` for tools. Commit both `pyproject.toml` and `poetry.lock`;
do not hand-edit the lockfile.

## Security

Do not include credentials, personal data or real patient data in source,
tests or pull requests. Demonstration data must remain explicitly labelled.
Use [SECURITY.md](SECURITY.md) for potential vulnerabilities.

## Documentation

Update setup and API guidance when behavior changes. Keep examples runnable and
distinguish synthetic values from real measurements.

## Updating the changelog

Add user-visible changes under the appropriate heading in the `Unreleased`
section of [CHANGELOG.md](CHANGELOG.md).

## Questions

Use GitHub issues for reproducible bugs, feature requests and development questions,
but do not post sensitive vulnerability details publicly.
