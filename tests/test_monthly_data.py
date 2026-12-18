"""Protect monthly source data, column definitions and reporting aggregations."""

import csv
import hashlib
import json
from pathlib import Path
from typing import Literal, NotRequired, TypedDict, cast

import pytest

DATA_DIRECTORY = Path(__file__).resolve().parents[1] / "data"


class Constraints(TypedDict):
    """Describe required values and optional count lower bounds."""

    required: bool
    minimum: NotRequired[int]


class Interval(TypedDict):
    """Describe inclusive elapsed-time bounds for a named reporting clock."""

    clock: str
    minimum_seconds: int
    maximum_seconds: int | None


class DataField(TypedDict):
    """Describe the column properties consumed by the dataset checks."""

    name: str
    type: Literal["string", "integer"]
    description: str
    constraints: Constraints
    unit: NotRequired[str]
    group: NotRequired[str]
    department_type: NotRequired[str]
    attendance_field: NotRequired[str]
    interval: NotRequired[Interval]


class Resource(TypedDict):
    """Identify a published monthly snapshot and its reconciliation evidence."""

    path: str
    period: str
    period_value: str
    sha256: str
    provider_row_count: int
    summary_row_count: int
    expected_aggregates: dict[str, int | float]


class Selector(TypedDict):
    """Identify the national summary using an exact source field value."""

    field: str
    equals: str


class Summary(TypedDict):
    """Define summary identifiers and exclusion from provider sums."""

    selector: Selector
    identifier_values: dict[str, str]
    include_in_provider_sums: bool


class RowRules(TypedDict):
    """Define provider identity separately from national summary rows."""

    provider_primary_key: list[str]
    summary: Summary


class Aggregation(TypedDict):
    """Describe an aggregate using only explicit source field references."""

    id: str
    operation: Literal["sum", "percentage"]
    unit: str
    sum_fields: list[str]
    subtract_fields: list[str]
    denominator_fields: NotRequired[list[str]]


class AggregationRules(TypedDict):
    """Define row selection and percentage handling."""

    row_selection: str
    percentage_zero_denominator_result: None
    percentage_round_decimal_places: int


class DataMetadata(TypedDict):
    """Type the metadata portions exercised by the consistency tests."""

    fields: list[DataField]
    resources: list[Resource]
    rows: RowRules
    aggregations: list[Aggregation]
    aggregation_rules: AggregationRules


type MonthlyData = list[tuple[Resource, list[dict[str, str]]]]


@pytest.fixture(name="metadata")
def load_metadata() -> DataMetadata:
    """Load the repository's machine-readable monthly data definitions.

    Returns:
        Column, resource, row and aggregation definitions.
    """
    return cast(
        DataMetadata,
        json.loads((DATA_DIRECTORY / "metadata.json").read_text(encoding="utf-8")),
    )


@pytest.fixture(name="monthly_data")
def load_monthly_data(metadata: DataMetadata) -> MonthlyData:
    """Load every registered snapshot without changing its source values.

    Args:
        metadata: Monthly data resource definitions.

    Returns:
        Resources paired with their raw CSV records.
    """
    snapshots: MonthlyData = []
    for resource in metadata["resources"]:
        with (DATA_DIRECTORY / resource["path"]).open(
            encoding="utf-8", newline=""
        ) as source:
            snapshots.append((resource, list(csv.DictReader(source))))
    return snapshots


def provider_rows(
    records: list[dict[str, str]], metadata: DataMetadata
) -> list[dict[str, str]]:
    """Select providers without counting the published national summary twice.

    Args:
        records: Raw records from one monthly publication.
        metadata: Definitions containing the summary selector.

    Returns:
        Records not matching the national summary selector.
    """
    selector = metadata["rows"]["summary"]["selector"]
    return [row for row in records if row[selector["field"]] != selector["equals"]]


def test_resources_preserve_source_and_columns(metadata: DataMetadata) -> None:
    """Keep original bytes, exact ordered headers and valid monthly file paths."""
    names = [field["name"] for field in metadata["fields"]]
    assert len(names) == len(set(names)) == 22
    assert metadata["resources"]
    assert len({item["period"] for item in metadata["resources"]}) == len(
        metadata["resources"]
    )
    for resource in metadata["resources"]:
        source = (DATA_DIRECTORY / resource["path"]).resolve()
        assert source.is_relative_to(DATA_DIRECTORY / "monthly")
        assert source.name == f"{resource['period']}.csv"
        assert hashlib.sha256(source.read_bytes()).hexdigest() == resource["sha256"]
        with source.open(encoding="utf-8", newline="") as csv_file:
            assert next(csv.reader(csv_file)) == names


def test_provider_values_and_summary_reconcile(
    metadata: DataMetadata, monthly_data: MonthlyData
) -> None:
    """Validate count types, provider identity and each published national sum."""
    fields = metadata["fields"]
    count_fields = [field for field in fields if field["type"] == "integer"]
    assert len(count_fields) == 18
    assert {field["type"] for field in fields[:4]} == {"string"}
    assert metadata["rows"]["summary"]["include_in_provider_sums"] is False
    for resource, records in monthly_data:
        providers = provider_rows(records, metadata)
        summaries = [row for row in records if row not in providers]
        assert len(providers) == resource["provider_row_count"]
        assert len(summaries) == resource["summary_row_count"] == 1
        assert {row["Period"] for row in providers} == {resource["period_value"]}
        keys = metadata["rows"]["provider_primary_key"]
        assert len({tuple(row[key] for key in keys) for row in providers}) == len(
            providers
        )
        for name, value in metadata["rows"]["summary"]["identifier_values"].items():
            assert summaries[0][name] == value
        for row in records:
            assert set(row) == {field["name"] for field in fields}
            for field in fields:
                assert field["description"]
                assert field["constraints"]["required"] and row[field["name"]]
            for field in count_fields:
                value = row[field["name"]]
                assert value.isascii() and value.isdecimal()
                assert field["constraints"]["minimum"] == 0
                assert int(value) >= field["constraints"]["minimum"]
                assert field["unit"] in {"attendances", "patients", "admissions"}
        for field in count_fields:
            name = field["name"]
            assert sum(int(row[name]) for row in providers) == int(summaries[0][name])


def test_aggregations_reconcile_published_results(
    metadata: DataMetadata, monthly_data: MonthlyData
) -> None:
    """Reproduce published totals and percentages from provider-only field sums."""
    rules = metadata["aggregation_rules"]
    assert rules["row_selection"] == "provider_rows_only"
    assert rules["percentage_zero_denominator_result"] is None
    numeric_names = {
        field["name"] for field in metadata["fields"] if field["type"] == "integer"
    }
    assert len({item["id"] for item in metadata["aggregations"]}) == len(
        metadata["aggregations"]
    )
    for resource, records in monthly_data:
        providers = provider_rows(records, metadata)
        totals = {
            name: sum(int(row[name]) for row in providers) for name in numeric_names
        }
        results: dict[str, int | float | None] = {}
        for formula in metadata["aggregations"]:
            additions = formula["sum_fields"]
            subtractions = formula["subtract_fields"]
            assert set(additions + subtractions) <= numeric_names
            assert len(additions) == len(set(additions))
            assert len(subtractions) == len(set(subtractions))
            value = sum(totals[name] for name in additions) - sum(
                totals[name] for name in subtractions
            )
            if formula["operation"] == "percentage":
                assert formula["unit"] == "percent"
                denominator_fields = formula["denominator_fields"]
                assert set(denominator_fields) <= numeric_names
                denominator = sum(totals[name] for name in denominator_fields)
                results[formula["id"]] = (
                    round(
                        100 * value / denominator,
                        rules["percentage_round_decimal_places"],
                    )
                    if denominator
                    else rules["percentage_zero_denominator_result"]
                )
            else:
                assert formula["operation"] == "sum"
                results[formula["id"]] = value
        assert results == resource["expected_aggregates"]


def test_wait_categories_match_attendances_and_dta_boundaries(
    metadata: DataMetadata, monthly_data: MonthlyData
) -> None:
    """Keep breach counts in matching attendance categories and DTA bands disjoint."""
    fields = {field["name"]: field for field in metadata["fields"]}
    breaches = [field for field in fields.values() if "attendance_field" in field]
    assert len(breaches) == 6
    assert len({field["attendance_field"] for field in breaches}) == 6
    for breach in breaches:
        attendance = fields[breach["attendance_field"]]
        assert attendance["department_type"] == breach["department_type"]
        assert attendance["group"] == (
            "booked_attendances"
            if breach["group"] == "booked_over_4_hours"
            else "ordinary_attendances"
        )
        for _, records in monthly_data:
            assert all(
                int(row[breach["name"]]) <= int(row[attendance["name"]])
                for row in records
            )
    first = fields["Patients who have waited 4-12 hs from DTA to admission"]["interval"]
    second = fields["Patients who have waited 12+ hrs from DTA to admission"][
        "interval"
    ]
    assert first == {
        "clock": "dta",
        "minimum_seconds": 14401,
        "maximum_seconds": 43200,
    }
    assert second == {
        "clock": "dta",
        "minimum_seconds": 43201,
        "maximum_seconds": None,
    }
