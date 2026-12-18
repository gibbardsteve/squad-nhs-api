"""Calculate dataset responses independently of the physical storage backend."""

from collections.abc import Mapping

from pydantic import BaseModel, ConfigDict, ValidationError

from squad_nhs_api.data import (
    DTA_FIRST,
    DTA_SECOND,
    OrganisationData,
    Resource,
    parse_csv,
    parse_metadata,
)
from squad_nhs_api.models import (
    DatasetInfo,
    DatasetList,
    DatasetMetrics,
    DatasetSummary,
    DecisionToAdmitWaits,
    OrganisationPage,
    OrganisationResult,
)
from squad_nhs_api.storage import (
    DatasetDataError,
    DatasetNotFoundError,
    DatasetStorage,
)


class AggregateValues(BaseModel):
    """Validate computed metadata formulas before using them in API responses."""

    model_config = ConfigDict(strict=True, extra="forbid")

    total_attendances: int
    booked_attendances: int
    attendances_over_4_hours: int
    attendances_within_4_hours: int
    attendances_within_4_hours_percentage: float | None
    total_emergency_admissions: int
    dta_delays_over_4_hours: int


class DatasetService:
    """Read validated monthly resources through a replaceable storage contract."""

    def __init__(self, storage: DatasetStorage) -> None:
        """Create a service from explicitly supplied byte storage.

        Args:
            storage: Local files or another implementation of DatasetStorage.

        Raises:
            DatasetDataError: The metadata is invalid.
            DatasetStorageError: The metadata cannot be read.
        """
        self.storage = storage
        self.metadata = parse_metadata(storage.read_bytes("metadata.json"))

    def list_datasets(self) -> DatasetList:
        """List publications registered in metadata, newest first.

        Returns:
            Reporting months, collection identity and publication provenance.
        """
        return DatasetList(
            items=[
                DatasetInfo(
                    month=resource.period,
                    dataset_id=self.metadata.dataset.id,
                    description=self.metadata.dataset.description,
                    publication_date=resource.release_date,
                    source_url=resource.source_url,
                )
                for resource in sorted(
                    self.metadata.resources, key=lambda item: item.period, reverse=True
                )
            ]
        )

    def load_month(self, month: str) -> tuple[Resource, list[OrganisationData]]:
        """Find a registered month and validate its original provider records.

        Args:
            month: Reporting month; never used as an arbitrary storage path.

        Returns:
            Resource metadata and sorted provider records.

        Raises:
            DatasetNotFoundError: The month is not registered.
            DatasetDataError: The resource is invalid.
            DatasetStorageError: The registered resource cannot be read.
        """
        resource = next(
            (item for item in self.metadata.resources if item.period == month), None
        )
        if resource is None:
            raise DatasetNotFoundError(f"Dataset month {month} not found")
        providers = parse_csv(
            self.storage.read_bytes(resource.path), self.metadata, resource
        )
        return resource, providers

    def aggregate(self, counts: Mapping[str, int]) -> AggregateValues:
        """Evaluate validated field-reference formulas on provider-only counts.

        Args:
            counts: Metric counts for one provider or national provider sums.

        Returns:
            Typed counts and a ratio of summed attendances, never averaged ratios.

        Raises:
            DatasetDataError: Formula results cannot form a valid response.
        """
        results: dict[str, int | float | None] = {}
        for formula in self.metadata.aggregations:
            value = sum(counts[name] for name in formula.sum_fields) - sum(
                counts[name] for name in formula.subtract_fields
            )
            if formula.operation == "percentage":
                denominator = sum(counts[name] for name in formula.denominator_fields)
                results[formula.id] = (
                    round(
                        100 * value / denominator,
                        self.metadata.aggregation_rules.percentage_round_decimal_places,
                    )
                    if denominator
                    else None
                )
            else:
                results[formula.id] = value
        try:
            return AggregateValues.model_validate(results)
        except ValidationError as error:
            raise DatasetDataError("Invalid computed dataset aggregates") from error

    def metrics(self, counts: Mapping[str, int]) -> DatasetMetrics:
        """Construct attendance and DTA metrics without mixing their clocks.

        Args:
            counts: Original or nationally summed metric counts.

        Returns:
            Public performance and DTA metrics.
        """
        values = self.aggregate(counts)
        return DatasetMetrics(
            attendances=values.total_attendances,
            attendances_over_four_hours=values.attendances_over_4_hours,
            within_four_hours_percentage=values.attendances_within_4_hours_percentage,
            emergency_admissions=values.total_emergency_admissions,
            decision_to_admit_waits=DecisionToAdmitWaits(
                over_four_up_to_twelve_hours=counts[DTA_FIRST],
                over_twelve_hours=counts[DTA_SECOND],
            ),
        )

    def summary(self, month: str) -> DatasetSummary:
        """Calculate national totals and reconcile the published aggregates.

        Args:
            month: Registered reporting month.

        Returns:
            National metrics excluding the CSV TOTAL row.

        Raises:
            DatasetDataError: Provider aggregates disagree with publication evidence.
        """
        resource, providers = self.load_month(month)
        counts = {
            field.name: sum(provider.counts[field.name] for provider in providers)
            for field in self.metadata.fields[4:]
        }
        if self.aggregate(counts).model_dump() != resource.expected_aggregates:
            raise DatasetDataError(
                "Computed aggregates disagree with publication evidence"
            )
        metrics = self.metrics(counts)
        return DatasetSummary(
            month=month,
            attendances=metrics.attendances,
            attendances_over_four_hours=metrics.attendances_over_four_hours,
            within_four_hours_percentage=metrics.within_four_hours_percentage,
            emergency_admissions=metrics.emergency_admissions,
            decision_to_admit_waits=metrics.decision_to_admit_waits,
        )

    def organisations(
        self,
        month: str,
        org_code: str | None,
        region: str | None,
        limit: int,
        offset: int,
    ) -> OrganisationPage:
        """Filter providers and paginate a stable organisation-code ordering.

        Args:
            month: Registered reporting month.
            org_code: Optional case-insensitive exact provider code.
            region: Optional case-insensitive exact region.
            limit: Maximum page size, validated by the API.
            offset: Number of filtered providers to skip, validated by the API.

        Returns:
            Filtered total and a page of provider metrics, excluding TOTAL.
        """
        _, providers = self.load_month(month)
        filtered = [
            provider
            for provider in providers
            if (org_code is None or provider.org_code.casefold() == org_code.casefold())
            and (region is None or provider.region.casefold() == region.casefold())
        ]
        items: list[OrganisationResult] = []
        for provider in filtered[offset : offset + limit]:
            metrics = self.metrics(provider.counts)
            items.append(
                OrganisationResult(
                    org_code=provider.org_code,
                    org_name=provider.org_name,
                    region=provider.region,
                    attendances=metrics.attendances,
                    attendances_over_four_hours=metrics.attendances_over_four_hours,
                    within_four_hours_percentage=metrics.within_four_hours_percentage,
                    emergency_admissions=metrics.emergency_admissions,
                    decision_to_admit_waits=metrics.decision_to_admit_waits,
                )
            )
        return OrganisationPage(
            month=month, total=len(filtered), limit=limit, offset=offset, items=items
        )
