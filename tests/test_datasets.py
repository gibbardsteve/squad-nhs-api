"""Verify dataset endpoints, replaceable storage and explicit data failures."""

import csv
import hashlib
import io
import json
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from squad_nhs_api.app import app
from squad_nhs_api.routes import get_dataset_storage
from squad_nhs_api.storage import (
    DatasetStorage,
    DatasetStorageError,
    LocalDatasetStorage,
)

DATA_DIRECTORY = Path(__file__).resolve().parents[1] / "data"
CSV_KEY = "monthly/2026-11.csv"
SUMMARY_PATH = "/api/v1/datasets/2026-11/summary"
ORGANISATIONS_PATH = "/api/v1/datasets/2026-11/organisations"


@dataclass
class MemoryStorage:
    """Provide independent object storage for adapter and failure tests."""

    objects: dict[str, bytes]
    reads: list[str] = field(default_factory=list)

    def read_bytes(self, key: str) -> bytes:
        """Read an object with the same explicit failure contract as local files.

        Args:
            key: Metadata or CSV relative key.

        Returns:
            Unmodified object bytes.

        Raises:
            DatasetStorageError: The object is absent.
        """
        self.reads.append(key)
        try:
            return self.objects[key]
        except KeyError as error:
            raise DatasetStorageError("Memory object unavailable") from error


@pytest.fixture(name="storage")
def memory_storage() -> MemoryStorage:
    """Provide real November source bytes through a non-filesystem adapter.

    Returns:
        Injectable object storage containing the manifest and snapshot.
    """
    return MemoryStorage(
        {
            "metadata.json": (DATA_DIRECTORY / "metadata.json").read_bytes(),
            CSV_KEY: (DATA_DIRECTORY / CSV_KEY).read_bytes(),
        }
    )


@pytest.fixture(name="client")
def dataset_client(storage: MemoryStorage) -> Iterator[TestClient]:
    """Inject byte storage without changing routes, parsing or calculations.

    Args:
        storage: Object storage to inject.

    Yields:
        Client using the supplied backend.
    """

    def override_storage() -> DatasetStorage:
        """Return the independent storage adapter.

        Returns:
            Storage implementation for this test.
        """
        return storage

    app.dependency_overrides[get_dataset_storage] = override_storage
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        del app.dependency_overrides[get_dataset_storage]


def replace_csv(storage: MemoryStorage, content: bytes) -> None:
    """Update snapshot integrity evidence to exercise deeper parser validation.

    Args:
        storage: Mutable test objects.
        content: Replacement source bytes.
    """
    manifest = json.loads(storage.objects["metadata.json"])
    manifest["resources"][0]["sha256"] = hashlib.sha256(content).hexdigest()
    storage.objects["metadata.json"] = json.dumps(manifest).encode()
    storage.objects[CSV_KEY] = content


def csv_bytes(rows: list[list[str]]) -> bytes:
    """Encode manipulated test records as an ordinary UTF-8 CSV.

    Args:
        rows: Header and data records.

    Returns:
        Encoded CSV bytes.
    """
    output = io.StringIO(newline="")
    csv.writer(output).writerows(rows)
    return output.getvalue().encode()


def test_list_datasets_uses_injected_storage(
    client: TestClient, storage: MemoryStorage
) -> None:
    """Return publication provenance from the supplied backend, not local fallback."""
    manifest = json.loads(storage.objects["metadata.json"])
    manifest["dataset"]["description"] = "Independent storage catalog"
    storage.objects["metadata.json"] = json.dumps(manifest).encode()

    response = client.get("/api/v1/datasets")

    assert response.status_code == 200
    assert response.json() == {
        "items": [
            {
                "month": "2026-11",
                "dataset_id": "nhs-england-monthly-ae",
                "description": "Independent storage catalog",
                "publication_date": "2026-12-10",
                "source_url": manifest["resources"][0]["source_url"],
            }
        ]
    }
    assert storage.reads == ["metadata.json"]


def test_national_summary(client: TestClient) -> None:
    """Reproduce real national totals with additive booked/ordinary categories."""
    response = client.get(SUMMARY_PATH)

    assert response.status_code == 200
    assert response.json() == {
        "month": "2026-11",
        "attendances": 2470936,
        "attendances_over_four_hours": 667153,
        "within_four_hours_percentage": 73.0,
        "emergency_admissions": 545583,
        "decision_to_admit_waits": {
            "over_four_up_to_twelve_hours": 82064,
            "over_twelve_hours": 62535,
        },
    }


def test_catalog_orders_registered_months_newest_first(
    client: TestClient, storage: MemoryStorage
) -> None:
    """Sort publication entries independently of their manifest order."""
    manifest = json.loads(storage.objects["metadata.json"])
    earlier = manifest["resources"][0].copy()
    earlier.update(
        {
            "period": "2026-10",
            "period_value": "MSitAE-OCTOBER-2026",
            "path": "monthly/2026-10.csv",
        }
    )
    manifest["resources"].insert(0, earlier)
    storage.objects["metadata.json"] = json.dumps(manifest).encode()

    response = client.get("/api/v1/datasets")

    assert response.status_code == 200
    assert [item["month"] for item in response.json()["items"]] == [
        "2026-11",
        "2026-10",
    ]


def test_summary_reconciles_publication_evidence(
    client: TestClient, storage: MemoryStorage, caplog: pytest.LogCaptureFixture
) -> None:
    """Reject incorrect expected totals even when the source CSV remains valid."""
    manifest = json.loads(storage.objects["metadata.json"])
    manifest["resources"][0]["expected_aggregates"]["total_attendances"] += 1
    storage.objects["metadata.json"] = json.dumps(manifest).encode()

    response = client.get(SUMMARY_PATH)

    assert response.status_code == 500
    assert response.json() == {"detail": "Dataset data is invalid."}
    assert "Computed aggregates disagree with publication evidence" in caplog.text


def test_organisation_pagination_excludes_total(client: TestClient) -> None:
    """Paginate all 191 providers in stable code order without a national row."""
    first = client.get(ORGANISATIONS_PATH, params={"limit": 100}).json()
    second = client.get(ORGANISATIONS_PATH, params={"limit": 100, "offset": 100}).json()
    codes = [item["org_code"] for item in first["items"] + second["items"]]

    assert first["total"] == second["total"] == 191
    assert first["limit"] == 100 and first["offset"] == 0
    assert second["offset"] == 100
    assert len(first["items"]) == 100 and len(second["items"]) == 91
    assert codes == sorted(set(codes))
    assert len(codes) == 191 and "TOTAL" not in codes
    assert first["items"][0]["org_code"] == "AAH"
    assert first["items"][0]["attendances"] == 660
    assert len(client.get(ORGANISATIONS_PATH).json()["items"]) == 50
    beyond = client.get(ORGANISATIONS_PATH, params={"offset": 999}).json()
    assert beyond["total"] == 191 and beyond["items"] == []


def test_provider_filters_keep_codes_as_strings(client: TestClient) -> None:
    """Combine case-insensitive exact filters while accepting longer provider codes."""
    response = client.get(
        ORGANISATIONS_PATH,
        params={
            "org_code": "ach01",
            "region": "nhs england south east",
        },
    )
    assert response.status_code == 200
    page = response.json()
    assert page["total"] == 1
    assert page["items"][0]["org_code"] == "ACH01"
    assert page["items"][0]["attendances"] == 5113
    for params in (
        {"org_code": "ACH01", "region": "NHS ENGLAND LONDON"},
        {"org_code": "TOTAL"},
        {"org_code": "UNKNOWN"},
    ):
        empty = client.get(ORGANISATIONS_PATH, params=params)
        assert empty.status_code == 200
        assert empty.json()["total"] == 0 and empty.json()["items"] == []
    region = client.get(
        ORGANISATIONS_PATH, params={"region": "NHS ENGLAND LONDON", "limit": 100}
    ).json()
    assert region["total"] > 0
    assert all(item["region"] == "NHS ENGLAND LONDON" for item in region["items"])


def test_zero_attendances_have_null_percentage(client: TestClient) -> None:
    """Distinguish undefined attendance performance from a real zero percentage."""
    response = client.get(ORGANISATIONS_PATH, params={"org_code": "RBQ"})

    assert response.status_code == 200
    result = response.json()["items"][0]
    assert result["attendances"] == 0
    assert result["within_four_hours_percentage"] is None
    assert result["emergency_admissions"] == 119


@pytest.mark.parametrize("endpoint", ["summary", "organisations"])
def test_missing_month_is_not_a_storage_failure(
    client: TestClient, storage: MemoryStorage, endpoint: str
) -> None:
    """Return 404 without deriving a storage key from an unregistered month."""
    response = client.get(f"/api/v1/datasets/2026-10/{endpoint}")

    assert response.status_code == 404
    assert response.json() == {"detail": "Dataset month 2026-10 not found"}
    assert storage.reads == ["metadata.json"]


@pytest.mark.parametrize(
    "params",
    [
        {"limit": "0"},
        {"limit": "101"},
        {"offset": "-1"},
        {"offset": "100001"},
        {"org_code": ""},
        {"org_code": "../"},
        {"region": ""},
        {"unexpected": "value"},
    ],
)
def test_invalid_filters_and_pagination(
    client: TestClient, params: dict[str, str]
) -> None:
    """Reject invalid or unknown query parameters rather than silently ignoring them."""
    assert client.get(ORGANISATIONS_PATH, params=params).status_code == 422


@pytest.mark.parametrize("month", ["2026-13", "202611", "not-a-month"])
def test_invalid_month_syntax(client: TestClient, month: str) -> None:
    """Validate reporting months before selecting any resource path."""
    assert client.get(f"/api/v1/datasets/{month}/summary").status_code == 422


def test_dataset_openapi_contract(client: TestClient) -> None:
    """Document dataset response schemas, reporting clocks, errors and query bounds."""
    document = client.get("/openapi.json").json()
    paths = document["paths"]
    for path, schema in (
        ("/api/v1/datasets", "DatasetList"),
        ("/api/v1/datasets/{month}/summary", "DatasetSummary"),
        ("/api/v1/datasets/{month}/organisations", "OrganisationPage"),
    ):
        operation = paths[path]["get"]
        assert operation["responses"]["200"]["content"]["application/json"][
            "schema"
        ] == {"$ref": f"#/components/schemas/{schema}"}
        assert {"404", "500", "503"} <= set(operation["responses"])
    summary = paths["/api/v1/datasets/{month}/summary"]["get"]
    assert "arrival" in summary["description"] and "DTA" in summary["description"]
    parameters = {
        item["name"]: item
        for item in paths["/api/v1/datasets/{month}/organisations"]["get"]["parameters"]
    }
    assert parameters["limit"]["schema"]["maximum"] == 100
    assert parameters["limit"]["schema"]["minimum"] == 1
    assert parameters["offset"]["schema"]["maximum"] == 100000
    assert {"month", "org_code", "region", "limit", "offset"} == set(parameters)
    dta = document["components"]["schemas"]["DecisionToAdmitWaits"]["properties"]
    assert "12:00:01" in dta["over_twelve_hours"]["description"]
    assert client.get("/docs").status_code == 200


@pytest.mark.parametrize("key", ["metadata.json", CSV_KEY])
def test_unavailable_storage_is_logged_without_fallback(
    client: TestClient,
    storage: MemoryStorage,
    caplog: pytest.LogCaptureFixture,
    key: str,
) -> None:
    """Return 503 for missing registered objects, never false 404 or local fallback."""
    del storage.objects[key]

    response = client.get(SUMMARY_PATH)

    assert response.status_code == 503
    assert response.json() == {"detail": "Dataset storage is unavailable."}
    assert "Dataset request failed" in caplog.text
    assert "Memory object unavailable" not in response.text


@pytest.mark.parametrize("problem", ["json", "collection", "path", "formula", "dta"])
def test_invalid_metadata_is_an_explicit_server_failure(
    client: TestClient,
    storage: MemoryStorage,
    caplog: pytest.LogCaptureFixture,
    problem: str,
) -> None:
    """Reject corrupt metadata and incompatible reporting assumptions."""
    manifest = json.loads(storage.objects["metadata.json"])
    if problem == "json":
        storage.objects["metadata.json"] = b"{invalid json"
    else:
        if problem == "collection":
            manifest["dataset"]["collection"] = "ECDS"
        elif problem == "path":
            manifest["resources"][0]["path"] = "../outside.csv"
        elif problem == "formula":
            manifest["aggregations"][0]["sum_fields"].pop()
        else:
            manifest["fields"][17]["interval"]["minimum_seconds"] = 43200
        storage.objects["metadata.json"] = json.dumps(manifest).encode()
    response = client.get(SUMMARY_PATH)

    assert response.status_code == 500
    assert response.json() == {"detail": "Dataset data is invalid."}
    assert storage.reads == ["metadata.json"]
    assert "Invalid dataset metadata" in caplog.text


@pytest.mark.parametrize(
    "problem",
    [
        "checksum",
        "header",
        "missing_value",
        "negative_count",
        "duplicate",
        "summary",
        "period",
        "breach",
        "utf8",
    ],
)
def test_invalid_csv_is_an_explicit_server_failure(
    client: TestClient,
    storage: MemoryStorage,
    caplog: pytest.LogCaptureFixture,
    problem: str,
) -> None:
    """Reject changed bytes and malformed provider or national summary records."""
    rows = list(csv.reader(io.StringIO(storage.objects[CSV_KEY].decode())))
    if problem == "checksum":
        storage.objects[CSV_KEY] += b"\n"
    elif problem == "utf8":
        replace_csv(storage, b"\xff")
    else:
        if problem == "header":
            rows[0][0] = "Unexpected period"
        elif problem == "missing_value":
            rows[1].pop()
        elif problem == "negative_count":
            rows[1][4] = "-1"
        elif problem == "duplicate":
            rows.insert(1, rows[1].copy())
        elif problem == "summary":
            rows[-1][4] = str(int(rows[-1][4]) + 1)
        elif problem == "period":
            rows[1][0] = "MSitAE-OCTOBER-2026"
        else:
            rows[1][10] = "1"
        replace_csv(storage, csv_bytes(rows))
    response = client.get(SUMMARY_PATH)

    assert response.status_code == 500
    assert response.json() == {"detail": "Dataset data is invalid."}
    assert "Dataset request failed" in caplog.text


def test_summary_row_position_is_irrelevant(
    client: TestClient, storage: MemoryStorage
) -> None:
    """Recognise TOTAL by its identifiers rather than assuming it is the last row."""
    rows = list(csv.reader(io.StringIO(storage.objects[CSV_KEY].decode())))
    rows.insert(1, rows.pop())
    replace_csv(storage, csv_bytes(rows))

    response = client.get(SUMMARY_PATH)

    assert response.status_code == 200
    assert response.json()["attendances"] == 2470936


def test_local_default_is_independent_of_working_directory(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Resolve repository-local data even when the server starts elsewhere."""
    monkeypatch.delenv("SQUAD_NHS_DATA_DIR", raising=False)
    monkeypatch.chdir(tmp_path)
    with TestClient(app) as local_client:
        response = local_client.get(SUMMARY_PATH)
    assert response.status_code == 200
    assert response.json()["attendances"] == 2470936


def test_absolute_data_directory_override(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, storage: MemoryStorage
) -> None:
    """Read explicitly configured storage instead of silently using repository files."""
    manifest = json.loads(storage.objects["metadata.json"])
    manifest["dataset"]["description"] = "Configured local directory"
    (tmp_path / "metadata.json").write_text(json.dumps(manifest), encoding="utf-8")
    monkeypatch.setenv("SQUAD_NHS_DATA_DIR", str(tmp_path))

    with TestClient(app) as local_client:
        catalog = local_client.get("/api/v1/datasets")
        missing_csv = local_client.get(SUMMARY_PATH)

    assert catalog.status_code == 200
    assert catalog.json()["items"][0]["description"] == "Configured local directory"
    assert missing_csv.status_code == 503


@pytest.mark.parametrize("root", ["", "relative/data"])
def test_relative_data_directory_override_is_rejected(
    monkeypatch: pytest.MonkeyPatch, root: str
) -> None:
    """Reject ambiguous deployment configuration rather than falling back."""
    monkeypatch.setenv("SQUAD_NHS_DATA_DIR", root)
    with TestClient(app) as local_client:
        assert local_client.get("/api/v1/datasets").status_code == 503


def test_local_storage_blocks_traversal_and_symlink_escape(tmp_path: Path) -> None:
    """Keep local object reads inside the configured storage root."""
    root = tmp_path / "data"
    root.mkdir()
    outside = tmp_path / "outside.csv"
    outside.write_bytes(b"outside test object")
    (root / "link.csv").symlink_to(outside)
    storage = LocalDatasetStorage(root)

    for key in ("../outside.csv", str(outside), "link.csv"):
        with pytest.raises(DatasetStorageError):
            storage.read_bytes(key)
