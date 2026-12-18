"""Define public dataset API response models and reporting-clock descriptions."""

from datetime import date

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class DatasetInfo(BaseModel):
    """Describe a registered monthly publication."""

    month: str = Field(description="Reporting month in YYYY-MM format.")
    dataset_id: str = Field(description="Identifier of the monthly data collection.")
    description: str = Field(description="Collection description from its metadata.")
    publication_date: date = Field(description="Official monthly publication date.")
    source_url: HttpUrl = Field(description="Original published CSV download URL.")


class DatasetList(BaseModel):
    """List registered monthly publications, newest month first."""

    items: list[DatasetInfo]


class DecisionToAdmitWaits(BaseModel):
    """Count disjoint DTA delays, not elapsed time from arrival.

    The DTA clock starts at decision to admit or completion of necessary A&E
    treatment, whichever is later, and ends at admission or qualifying departure.
    """

    over_four_up_to_twelve_hours: int = Field(
        ge=0, description="Patients waiting 04:00:01 through 12:00:00 on the DTA clock."
    )
    over_twelve_hours: int = Field(
        ge=0, description="Patients waiting at least 12:00:01 on the DTA clock."
    )


class DatasetMetrics(BaseModel):
    """Report attendance performance separately from decision-to-admit delays."""

    attendances: int = Field(
        ge=0, description="Sum of all six ordinary and booked attendance categories."
    )
    attendances_over_four_hours: int = Field(
        ge=0,
        description=(
            "All six attendance categories exceeding 04:00:00 under the published "
            "ordinary arrival-based and booked appointment-based clocks, not DTA."
        ),
    )
    within_four_hours_percentage: float | None = Field(
        ge=0,
        le=100,
        description=(
            "100 * (attendances - over-four-hour attendances) / attendances, "
            "rounded to one decimal place. Null when there are no attendances."
        ),
    )
    emergency_admissions: int = Field(
        ge=0,
        description="All three via-A&E categories plus other emergency admissions.",
    )
    decision_to_admit_waits: DecisionToAdmitWaits


class DatasetSummary(DatasetMetrics):
    """Report national metrics calculated from provider sums, excluding TOTAL."""

    month: str = Field(description="Reporting month in YYYY-MM format.")


class OrganisationResult(DatasetMetrics):
    """Report a provider's original identity and monthly metrics."""

    org_code: str = Field(
        description="Provider code kept as a string, including longer codes."
    )
    org_name: str = Field(description="Reporting organisation name.")
    region: str = Field(description="Parent NHS England region from the original CSV.")


class OrganisationPage(BaseModel):
    """Paginate filtered providers in ascending organisation-code order."""

    month: str
    total: int = Field(
        ge=0, description="Number of providers matching all filters before pagination."
    )
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0, le=100000)
    items: list[OrganisationResult]


class OrganisationQuery(BaseModel):
    """Validate exact provider filters and bounded pagination parameters."""

    model_config = ConfigDict(extra="forbid")

    org_code: str | None = Field(
        default=None,
        min_length=1,
        max_length=64,
        pattern=r"^[A-Za-z0-9]+$",
        description="Case-insensitive exact provider code, including longer codes.",
    )
    region: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
        description="Case-insensitive exact Parent Org, e.g. NHS ENGLAND LONDON.",
    )
    limit: int = Field(default=50, ge=1, le=100, description="Page size, at most 100.")
    offset: int = Field(
        default=0,
        ge=0,
        le=100000,
        description="Number of filtered organisations to skip.",
    )


class ErrorResponse(BaseModel):
    """Describe an explicit API error without exposing internal storage details."""

    detail: str
