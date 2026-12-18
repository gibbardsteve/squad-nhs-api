# Squad NHS API

A Python 3.13 typed FastAPI service for published monthly NHS England MSitAE A&E
attendance and emergency admission data. Poetry manages dependencies.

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
| `GET /api/v1/datasets` | Registered monthly publications and provenance |
| `GET /api/v1/datasets/{month}/summary` | National attendance, admission and DTA metrics |
| `GET /api/v1/datasets/{month}/organisations` | Filtered, paginated provider metrics |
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

### Published monthly dataset endpoints

```sh
curl http://127.0.0.1:8000/api/v1/datasets
curl http://127.0.0.1:8000/api/v1/datasets/2026-11/summary
curl 'http://127.0.0.1:8000/api/v1/datasets/2026-11/organisations?org_code=ACH01'
curl 'http://127.0.0.1:8000/api/v1/datasets/2026-11/organisations?region=NHS%20ENGLAND%20LONDON&limit=20&offset=0'
```

The catalog returns `items` with `month`, `dataset_id`, `description`,
`publication_date` and `source_url`, newest month first. It lists metadata entries;
CSV integrity is checked when a summary or provider page is requested.

The national summary for November 2026 is:

```json
{
  "month": "2026-11",
  "attendances": 2470936,
  "attendances_over_four_hours": 667153,
  "within_four_hours_percentage": 73.0,
  "emergency_admissions": 545583,
  "decision_to_admit_waits": {
    "over_four_up_to_twelve_hours": 82064,
    "over_twelve_hours": 62535
  }
}
```

National results sum providers and exclude `TOTAL`. Performance uses all six
additive ordinary/booked attendance categories and a ratio of summed counts, never
an average of provider percentages. Ordinary attendance clocks are arrival-based;
booked attendance clocks are appointment-based, as detailed in the metadata.
DTA delays use a separate decision-to-admit clock, **not time from arrival**;
their disjoint bands are 04:00:01-12:00:00 and at least 12:00:01.
Percentages are rounded to one decimal place and are `null` for zero attendances.

Provider responses contain `month`, filtered `total`, `limit`, `offset` and
`items`. Each item has `org_code`, `org_name`, `region` and the same performance/DTA
metrics as the summary. The `org_code` and `region` filters are case-insensitive
exact matches combined with AND. Results sort lexicographically by original
organisation code; codes remain strings. `limit` defaults to 50 (1-100), and
`offset` defaults to 0 (0-100000). No matches or an offset beyond the filtered
results returns an empty page. Unknown query parameters are rejected.

An unregistered valid month returns 404; invalid month syntax or query parameters
returns 422. Unreadable registered storage returns 503, while invalid metadata,
checksums, schemas or counts return 500. Storage/data errors are logged on the
server, with generic responses that do not expose filesystem details. No storage
failure falls back to demonstration data, an empty dataset or another backend.
Swagger UI and OpenAPI include the typed models, query bounds and error responses.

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

The published data endpoints read these resources; the separate demonstration
endpoint still returns synthetic data.

## Storage configuration and extension

Local storage is the default. Development resolves `data/` relative to the source
package's repository root, **not the current working directory**. Override with an
absolute directory containing `metadata.json` and `monthly/`:

```sh
SQUAD_NHS_DATA_DIR=/absolute/path/to/data make run
```

An empty or relative override is an error, not a fallback. Wheel installations do
not bundle data and must set this override explicitly. The Podman image includes
the repository snapshot under `/app/data` and sets the override accordingly, so
`make podman-run` serves the published endpoints. To mount newer data read-only:

```sh
podman run --rm -p 127.0.0.1:8000:8000 \
  -v "$PWD/data:/datasets:ro" -e SQUAD_NHS_DATA_DIR=/datasets squad-nhs-api:local
```

The `DatasetStorage` protocol exposes `read_bytes(key)` for relative POSIX keys.
`LocalDatasetStorage` confines filesystem reads to its configured root, including
symlink checks. API path parameters select registered metadata entries; they do
not become arbitrary file paths.

For a future GCP bucket adapter, implement that same byte-read contract and
raise `DatasetStorageError` for unavailable objects. Supply it by overriding
`get_dataset_storage` in FastAPI's `app.dependency_overrides`; keep metadata and
CSV keys/layout unchanged. No endpoint or calculation changes are required.
No GCP client, credentials or cloud dependencies are included now.

Storage access, validated parsing, calculations, response models and routes live
in separate modules. Metadata is read afresh per request; requested CSVs are
checked against their SHA-256, exact columns, non-negative counts, provider identity,
matching breach categories and national summary. National summaries also reconcile
the published aggregate evidence. No cache or streaming ingestion is implemented;
current monthly snapshots are small and read fully.
The parser supports `metadata_version: "1.0.0"` and the documented 22-column
MSitAE contract. A changed schema requires reviewing parser support and tests as
well as updating the metadata version.

## Extending the code

The application is in `src/squad_nhs_api/app.py`; tests are in `tests/`.
Add typed Pydantic models and focused API tests when introducing real data.
Follow [CONTRIBUTING.md](CONTRIBUTING.md), record changes in
[CHANGELOG.md](CHANGELOG.md), and use [RELEASING.md](RELEASING.md) for releases.
See [SECURITY.md](SECURITY.md) for vulnerability reporting.

## Known limitations

- The demonstration endpoint is synthetic; published dataset endpoints serve
  repository snapshots. There is no live NHS download, database or GCP integration.
- This is a local development framework, not a production deployment.
  Authentication, rate limiting, TLS and deployment infrastructure are not included.
- Swagger UI and ReDoc load FastAPI's default assets from public CDNs, so the
  interactive documentation needs internet access. The API and OpenAPI document do
  not need external network access.
