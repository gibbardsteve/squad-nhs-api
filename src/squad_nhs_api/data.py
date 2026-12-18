"""Validate monthly metadata and parse unchanged provider-level CSV snapshots."""

import csv
import hashlib
import io
from dataclasses import dataclass
from datetime import date
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    ValidationError,
    model_validator,
)

from squad_nhs_api.storage import DatasetDataError

MONTH_PATTERN = r"^[0-9]{4}-(0[1-9]|1[0-2])$"
DTA_FIRST = "Patients who have waited 4-12 hs from DTA to admission"
DTA_SECOND = "Patients who have waited 12+ hrs from DTA to admission"
IDENTIFIERS = ("Period", "Org Code", "Parent Org", "Org name")

type Month = Annotated[str, Field(pattern=MONTH_PATTERN)]
type FieldGroup = Literal[
    "ordinary_attendances",
    "booked_attendances",
    "ordinary_over_4_hours",
    "booked_over_4_hours",
    "dta_delays",
    "emergency_admissions",
]


class MetadataModel(BaseModel):
    """Validate consumed metadata properties without coercing JSON counts."""

    model_config = ConfigDict(strict=True, allow_inf_nan=False)


class DatasetDefinition(MetadataModel):
    """Identify the published monthly aggregate collection."""

    id: str = Field(min_length=1)
    description: str = Field(min_length=1)
    collection: Literal["MSitAE"]


class Resource(MetadataModel):
    """Identify one monthly resource and its integrity evidence."""

    path: str = Field(pattern=r"^monthly/[0-9]{4}-(0[1-9]|1[0-2])\.csv$")
    period: Month
    period_value: str
    release_date: date
    source_url: HttpUrl
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    provider_row_count: int = Field(ge=0)
    summary_row_count: Literal[1]
    expected_aggregates: dict[str, int | float | None]


class ColumnConstraints(MetadataModel):
    """Require nonempty identifiers and non-negative integer count fields."""

    required: Literal[True]
    minimum: int | None = None


class WaitInterval(MetadataModel):
    """Define inclusive bounds for the DTA clock."""

    clock: Literal["dta"]
    minimum_seconds: int
    maximum_seconds: int | None


class DataField(MetadataModel):
    """Define the source fields needed for parsing and attendance grouping."""

    name: str
    type: Literal["string", "integer"]
    constraints: ColumnConstraints
    group: FieldGroup | None = None
    unit: Literal["attendances", "patients", "admissions"] | None = None
    department_type: Literal["type_1", "type_2", "other"] | None = None
    attendance_field: str | None = None
    interval: WaitInterval | None = None


class SummarySelector(MetadataModel):
    """Identify the national summary without depending on CSV row position."""

    field: Literal["Org Code"]
    equals: Literal["TOTAL"]


class SummaryRules(MetadataModel):
    """Retain national summary identifiers but exclude their values from sums."""

    selector: SummarySelector
    identifier_values: dict[str, str]
    include_in_provider_sums: Literal[False]


class RowRules(MetadataModel):
    """Define provider identity separately from national summary records."""

    provider_primary_key: list[str]
    summary: SummaryRules


class CsvFormat(MetadataModel):
    """Describe the supported original publication format."""

    encoding: Literal["utf-8"]
    format: Literal["csv"]
    delimiter: Literal[","]
    header: Literal[True]


class Aggregation(MetadataModel):
    """Calculate an aggregate using explicit source fields only."""

    id: str
    operation: Literal["sum", "percentage"]
    sum_fields: list[str]
    subtract_fields: list[str]
    denominator_fields: list[str] = Field(default_factory=list)


class AggregationRules(MetadataModel):
    """Specify provider-only aggregation and undefined zero-denominator ratios."""

    row_selection: Literal["provider_rows_only"]
    percentage_zero_denominator_result: None
    percentage_round_decimal_places: Literal[1]


class Metadata(MetadataModel):
    """Validate the metadata contract used by the dataset service."""

    metadata_version: Literal["1.0.0"]
    dataset: DatasetDefinition
    storage: CsvFormat
    fields: list[DataField]
    rows: RowRules
    resources: list[Resource]
    aggregation_rules: AggregationRules
    aggregations: list[Aggregation]

    def columns(self, *groups: FieldGroup) -> list[str]:
        """Select source columns belonging to the supplied reporting groups.

        Args:
            groups: Reporting categories to include.

        Returns:
            Ordered, exact source column names.
        """
        return [field.name for field in self.fields if field.group in groups]

    @model_validator(mode="after")
    def validate_contract(self) -> Self:
        """Reject ambiguous fields, summary rules, formulas and resource paths.

        Returns:
            Validated metadata.

        Raises:
            ValueError: The manifest disagrees with the supported MSitAE contract.
        """
        names = [field.name for field in self.fields]
        if len(names) != 22 or len(set(names)) != 22:
            raise ValueError("Expected 22 unique source fields")
        if tuple(names[:4]) != IDENTIFIERS:
            raise ValueError("Unexpected provider identifier fields")
        if any(field.type != "string" for field in self.fields[:4]):
            raise ValueError("Provider identifiers must be strings")
        if any(
            field.group is not None or field.attendance_field is not None
            for field in self.fields[:4]
        ):
            raise ValueError("Identifiers cannot define metric groups or breach fields")
        if self.rows.provider_primary_key != ["Period", "Org Code"]:
            raise ValueError("Unexpected provider primary key")
        if self.rows.summary.identifier_values != dict.fromkeys(IDENTIFIERS, "TOTAL"):
            raise ValueError("Unexpected national summary identifiers")
        validate_field_groups(self)
        validate_formulas(self)
        periods = [resource.period for resource in self.resources]
        if len(periods) != len(set(periods)):
            raise ValueError("Duplicate monthly resource")
        months = (
            "JANUARY",
            "FEBRUARY",
            "MARCH",
            "APRIL",
            "MAY",
            "JUNE",
            "JULY",
            "AUGUST",
            "SEPTEMBER",
            "OCTOBER",
            "NOVEMBER",
            "DECEMBER",
        )
        for resource in self.resources:
            year, month = resource.period.split("-")
            if resource.path != f"monthly/{resource.period}.csv":
                raise ValueError("Resource path must match its reporting month")
            if resource.period_value != f"MSitAE-{months[int(month) - 1]}-{year}":
                raise ValueError("Resource Period token must match its month")
            if set(resource.expected_aggregates) != {
                formula.id for formula in self.aggregations
            }:
                raise ValueError("Publication evidence must cover all aggregates")
        return self


def validate_field_groups(metadata: Metadata) -> None:
    """Check additive groups, paired breach fields and precise DTA intervals.

    Args:
        metadata: Parsed monthly reporting definitions.

    Raises:
        ValueError: Reporting fields have incompatible types or categories.
    """
    sizes: dict[FieldGroup, int] = {
        "ordinary_attendances": 3,
        "booked_attendances": 3,
        "ordinary_over_4_hours": 3,
        "booked_over_4_hours": 3,
        "dta_delays": 2,
        "emergency_admissions": 4,
    }
    if any(len(metadata.columns(group)) != size for group, size in sizes.items()):
        raise ValueError("Unexpected reporting group sizes")
    by_name = {field.name: field for field in metadata.fields}
    for field in metadata.fields[4:]:
        if field.type != "integer" or field.constraints.minimum != 0:
            raise ValueError("Metrics must be non-negative integer counts")
        expected_unit = (
            "patients"
            if field.group == "dta_delays"
            else "admissions"
            if field.group == "emergency_admissions"
            else "attendances"
        )
        if field.unit != expected_unit:
            raise ValueError("Unexpected metric units")
        if field.group not in ("ordinary_over_4_hours", "booked_over_4_hours"):
            if field.attendance_field is not None:
                raise ValueError("Only breach fields can reference attendance fields")
        if field.group in ("ordinary_over_4_hours", "booked_over_4_hours"):
            attendance = by_name.get(field.attendance_field or "")
            group = (
                "ordinary_attendances"
                if field.group == "ordinary_over_4_hours"
                else "booked_attendances"
            )
            if (
                attendance is None
                or attendance.group != group
                or attendance.department_type != field.department_type
            ):
                raise ValueError("Breach field must match its attendance category")
    for group in tuple(sizes)[:4]:
        departments = {
            field.department_type for field in metadata.fields if field.group == group
        }
        if departments != {"type_1", "type_2", "other"}:
            raise ValueError("Attendance groups must cover all three department types")
    for name, minimum, maximum in (
        (DTA_FIRST, 14401, 43200),
        (DTA_SECOND, 43201, None),
    ):
        interval_field = by_name.get(name)
        if (
            interval_field is None
            or interval_field.group != "dta_delays"
            or interval_field.interval is None
            or interval_field.interval.minimum_seconds != minimum
            or interval_field.interval.maximum_seconds != maximum
        ):
            raise ValueError("Unsupported DTA waiting-time bands")


def validate_formulas(metadata: Metadata) -> None:
    """Check explicit formulas against the documented additive field groups.

    Args:
        metadata: Parsed metadata and aggregation formulas.

    Raises:
        ValueError: A formula omits, repeats or mixes reporting categories.
    """
    attendances = metadata.columns("ordinary_attendances", "booked_attendances")
    breaches = metadata.columns("ordinary_over_4_hours", "booked_over_4_hours")
    expected = {
        "total_attendances": (attendances, [], []),
        "booked_attendances": (metadata.columns("booked_attendances"), [], []),
        "attendances_over_4_hours": (breaches, [], []),
        "attendances_within_4_hours": (attendances, breaches, []),
        "attendances_within_4_hours_percentage": (attendances, breaches, attendances),
        "total_emergency_admissions": (
            metadata.columns("emergency_admissions"),
            [],
            [],
        ),
        "dta_delays_over_4_hours": (metadata.columns("dta_delays"), [], []),
    }
    if {formula.id for formula in metadata.aggregations} != set(expected):
        raise ValueError("Unexpected aggregate definitions")
    if len(metadata.aggregations) != len(expected):
        raise ValueError("Duplicate aggregate definitions")
    for formula in metadata.aggregations:
        actual = (
            formula.sum_fields,
            formula.subtract_fields,
            formula.denominator_fields,
        )
        if any(
            len(fields) != len(set(fields)) or set(fields) != set(required)
            for fields, required in zip(actual, expected[formula.id], strict=True)
        ):
            raise ValueError("Aggregate fields disagree with reporting groups")
        operation = "percentage" if formula.denominator_fields else "sum"
        if formula.operation != operation:
            raise ValueError("Unexpected aggregate operation")


def parse_metadata(content: bytes) -> Metadata:
    """Parse and validate the storage manifest.

    Args:
        content: Original JSON object bytes.

    Returns:
        Validated metadata.

    Raises:
        DatasetDataError: Metadata is malformed or violates the data contract.
    """
    try:
        return Metadata.model_validate_json(content)
    except ValidationError as error:
        raise DatasetDataError("Invalid dataset metadata") from error


@dataclass(frozen=True)
class OrganisationData:
    """Store one provider's original identity and validated metric counts."""

    org_code: str
    org_name: str
    region: str
    counts: dict[str, int]


def parse_record(values: list[str], metadata: Metadata) -> OrganisationData:
    """Validate source identifiers and counts before constructing a provider.

    Args:
        values: One complete source row.
        metadata: Validated column definitions.

    Returns:
        Parsed organisation identity and counts.

    Raises:
        DatasetDataError: Values are missing, non-integer or inconsistent.
    """
    if len(values) != len(metadata.fields) or any(not value for value in values):
        raise DatasetDataError("Missing or extra CSV values")
    row = dict(zip((field.name for field in metadata.fields), values, strict=True))
    counts: dict[str, int] = {}
    for field in metadata.fields[4:]:
        value = row[field.name]
        if not value.isascii() or not value.isdecimal():
            raise DatasetDataError("CSV metrics must be non-negative integers")
        try:
            counts[field.name] = int(value)
        except ValueError as error:
            raise DatasetDataError(
                "CSV integer exceeds supported parsing limits"
            ) from error
    for field in metadata.fields:
        if (
            field.attendance_field
            and counts[field.name] > counts[field.attendance_field]
        ):
            raise DatasetDataError("Breach count exceeds its attendance count")
    return OrganisationData(row["Org Code"], row["Org name"], row["Parent Org"], counts)


def parse_csv(
    content: bytes, metadata: Metadata, resource: Resource
) -> list[OrganisationData]:
    """Validate a snapshot's bytes, records, provider identity and national totals.

    Args:
        content: Original CSV bytes.
        metadata: Validated reporting definitions.
        resource: Expected monthly identity and checksum.

    Returns:
        Provider records only, sorted lexicographically by organisation code.

    Raises:
        DatasetDataError: The snapshot violates its integrity or reporting rules.
    """
    if hashlib.sha256(content).hexdigest() != resource.sha256:
        raise DatasetDataError("Dataset checksum mismatch")
    try:
        records = list(
            csv.reader(io.StringIO(content.decode("utf-8"), newline=""), strict=True)
        )
    except (UnicodeDecodeError, csv.Error) as error:
        raise DatasetDataError("Invalid UTF-8 CSV") from error
    if not records or records[0] != [field.name for field in metadata.fields]:
        raise DatasetDataError("CSV header disagrees with metadata")
    providers: dict[str, OrganisationData] = {}
    summaries: list[OrganisationData] = []
    for values in records[1:]:
        organisation = parse_record(values, metadata)
        if organisation.org_code == metadata.rows.summary.selector.equals:
            if tuple(values[:4]) != ("TOTAL",) * 4:
                raise DatasetDataError("Invalid national summary identifiers")
            summaries.append(organisation)
        else:
            if values[0] != resource.period_value or organisation.org_code in providers:
                raise DatasetDataError("Wrong reporting period or duplicate provider")
            providers[organisation.org_code] = organisation
    if len(providers) != resource.provider_row_count or len(summaries) != 1:
        raise DatasetDataError("Unexpected provider or summary row count")
    for name, value in summaries[0].counts.items():
        if sum(provider.counts[name] for provider in providers.values()) != value:
            raise DatasetDataError("National TOTAL disagrees with provider sums")
    return sorted(providers.values(), key=lambda provider: provider.org_code)
