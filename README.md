# Squad NHS API

A Python 3.13, typed FastAPI framework for services using publicly available
data. Poetry manages application and development dependencies.

## Requirements

- Python 3.13 in a dedicated conda environment
- Poetry 2.2.1
- Make
- Podman (optional, for containers)

No external service credentials or dataset are required for the demonstration.

## Install and run locally

### 1. Install dependencies

Create an isolated environment; do not use the shared conda base environment:

```sh
conda create --prefix ./.conda python=3.13 pip
conda activate ./.conda
python -m pip install "poetry==2.2.1"
export POETRY_VIRTUALENVS_CREATE=false
make install
```

Keep the dedicated environment activated for all Makefile commands. Poetry
installs into that environment. Commit `poetry.lock` whenever dependencies change.

### 2. Run the API

```sh
make run
```

Open [Swagger UI](http://127.0.0.1:8000/docs) to inspect and try the endpoint.
The [OpenAPI definition](http://127.0.0.1:8000/openapi.json) describes the
Pydantic response schema and its constraints.

## Build and run with containers

Install Podman and start its machine if required on macOS:

```sh
podman machine init   # only if no machine exists
podman machine start
make podman-build
make podman-run
```

The image installs only runtime dependencies from the Poetry lockfile and runs
as a non-root user. Its host port is bound to loopback. The Python 3.13 base-image
tag is mutable: pin a reviewed digest for reproducible production deployment.

## Routes

| Route | Purpose |
| --- | --- |
| `GET /api/v1/demo/indicator` | Fixed demonstration indicator, not real NHS data |
| `GET /docs` | Swagger UI |
| `GET /openapi.json` | Generated OpenAPI definition |
| `GET /redoc` | FastAPI's default alternative API documentation |

```sh
curl http://127.0.0.1:8000/api/v1/demo/indicator
```

```json
{
  "name": "example_indicator",
  "value": 42,
  "unit": "example units",
  "data_source": "demonstration"
}
```

## Development checks

```sh
make test       # pytest endpoint and generated documentation contract tests
make lint       # Ruff (including formatting), mypy, pylint and Bandit
make check      # package/lock consistency, lint and tests
make format     # format Python code
make build      # build wheel and source distribution
make help
```

Python uses strict typing and Google-style module, class and function docstrings.
Bandit scans application source; pytest assertions remain in tests.

## Monthly published data

Store original monthly NHS England MSitAE CSV files in `data/monthly/YYYY-MM.csv`.
The November 2026 publication is [data/monthly/2026-11.csv](data/monthly/2026-11.csv).
[data/metadata.json](data/metadata.json) defines all 22 exact column names, types,
units, department groups, reporting clocks, source links and machine-readable
aggregation formulas. Resource paths in the JSON are relative to its directory.

These are published provider-level counts, not patient-level ECDS data. All
18 numeric columns contain non-negative integer counts, not percentages.
Organisation codes remain strings, including codes longer than three characters.
Keep the raw `TOTAL` row but exclude it from provider sums to avoid double counting.
The three ordinary and three booked attendance categories are additive. DTA
delay bands measure time from the DTA clock, not arrival; the `12+ hrs` column
begins at 12:00:01. The metadata explains the full clock and category rules.
Do not apply supplementary ECDS suppression, rounding or minimum-attendance rules.

To add a future month:

1. Save the original published CSV as `data/monthly/YYYY-MM.csv`, without
   rewriting headers, values, line endings or the summary row.
2. Append a resource to `data/metadata.json` with its reporting month and exact
   `Period` token, release date, original source and commentary URLs, SHA-256,
   provider/summary row counts and reconciled published aggregates. Calculate the
   hash with `shasum -a 256 data/monthly/YYYY-MM.csv`.
3. Confirm the columns and definitions still match the metadata. For a changed
   schema, review the definitions and increment `metadata_version`; do not guess
   missing values or silently convert them to zero.
4. Run `make check`. The data tests check every registered month for byte
   integrity, column/types consistency, provider identity, summary reconciliation,
   matching attendance/breach categories and published aggregation results.

No data API endpoint or runtime ingestion is added: the existing demonstration
endpoint still returns synthetic data. Monthly files are repository resources,
not bundled into the application package or image.

## Extending the code

The application is in `src/squad_nhs_api/app.py`; tests are in `tests/`.
Add typed Pydantic models and focused API tests when introducing real data.
Follow [CONTRIBUTING.md](CONTRIBUTING.md), record changes in
[CHANGELOG.md](CHANGELOG.md), and use [RELEASING.md](RELEASING.md) for releases.
See [SECURITY.md](SECURITY.md) for vulnerability reporting.

## Known limitations

- The endpoint serves deterministic **demonstration data, not real NHS data**.
  Published monthly CSV snapshots are stored separately; no database, credentials,
  live data-source integration or real-data endpoint is included.
- This is a local development framework, not a production deployment.
  Authentication, rate limiting, TLS and deployment infrastructure are not included.
- Swagger UI and ReDoc load FastAPI's default assets from public CDNs, so the
  interactive documentation needs internet access. The API and OpenAPI document do
  not need external network access.
