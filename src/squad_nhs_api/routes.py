"""Expose typed monthly dataset endpoints using replaceable storage dependencies."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from squad_nhs_api.data import MONTH_PATTERN
from squad_nhs_api.models import (
    DatasetList,
    DatasetSummary,
    ErrorResponse,
    OrganisationPage,
    OrganisationQuery,
)
from squad_nhs_api.service import DatasetService
from squad_nhs_api.storage import (
    DatasetStorage,
    LocalDatasetStorage,
    default_data_directory,
)

router = APIRouter(
    prefix="/api/v1/datasets",
    tags=["Monthly datasets"],
    responses={
        404: {"model": ErrorResponse, "description": "Reporting month not registered."},
        500: {
            "model": ErrorResponse,
            "description": "Invalid dataset metadata or contents.",
        },
        503: {
            "model": ErrorResponse,
            "description": "Configured dataset storage is unavailable.",
        },
    },
)


def get_dataset_storage() -> DatasetStorage:
    """Provide default local storage without depending on the current directory.

    Returns:
        A local adapter; override this dependency to supply another backend.
    """
    return LocalDatasetStorage(default_data_directory())


def get_dataset_service(
    storage: Annotated[DatasetStorage, Depends(get_dataset_storage)],
) -> DatasetService:
    """Construct a service independently of its injected storage implementation.

    Args:
        storage: Backend supplying the metadata and original CSV bytes.

    Returns:
        A service with freshly validated metadata.
    """
    return DatasetService(storage)


type ServiceDependency = Annotated[DatasetService, Depends(get_dataset_service)]
type ReportingMonth = Annotated[
    str,
    Path(pattern=MONTH_PATTERN, description="Reporting month, for example 2026-11."),
]


@router.get(
    "",
    response_model=DatasetList,
    summary="List monthly dataset publications",
    description=(
        "List months registered in metadata, newest first, with publication dates "
        "and original CSV source URLs. CSV contents are validated when requested."
    ),
)
def list_datasets(service: ServiceDependency) -> DatasetList:
    """List registered publications.

    Args:
        service: Injected monthly data service.

    Returns:
        Available publication metadata.
    """
    return service.list_datasets()


@router.get(
    "/{month}/summary",
    response_model=DatasetSummary,
    summary="Get national monthly A&E metrics",
    description=(
        "Sum provider records, excluding the TOTAL row. Include all six additive "
        "ordinary/booked attendance categories; calculate national performance "
        "from summed counts, not average provider percentages. Ordinary clocks "
        "are arrival-based and booked clocks appointment-based. DTA delays use "
        "a separate decision-to-admit clock, not elapsed time from arrival."
    ),
)
def get_summary(month: ReportingMonth, service: ServiceDependency) -> DatasetSummary:
    """Return national metrics for a registered month.

    Args:
        month: Validated reporting month.
        service: Injected monthly data service.

    Returns:
        Reconciled national attendance, admission and DTA metrics.
    """
    return service.summary(month)


@router.get(
    "/{month}/organisations",
    response_model=OrganisationPage,
    summary="Get organisation-level monthly metrics",
    description=(
        "Exclude TOTAL, apply case-insensitive exact org_code and region filters "
        "together, then sort by original organisation code before pagination. "
        "total counts all matching providers; no matches or an offset beyond "
        "the results returns an empty items list. DTA and attendance clocks differ."
    ),
)
def get_organisations(
    month: ReportingMonth,
    service: ServiceDependency,
    query: Annotated[OrganisationQuery, Query()],
) -> OrganisationPage:
    """Return filtered, paginated provider metrics.

    Args:
        month: Validated reporting month.
        service: Injected monthly data service.
        query: Validated optional provider filters and bounded pagination.

    Returns:
        Organisation identities and monthly performance metrics.
    """
    return service.organisations(
        month, query.org_code, query.region, query.limit, query.offset
    )
