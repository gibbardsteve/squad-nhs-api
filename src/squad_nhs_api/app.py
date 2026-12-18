"""Define the FastAPI application, dataset errors and demonstration endpoint."""

import logging
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from squad_nhs_api.routes import router
from squad_nhs_api.storage import (
    DatasetError,
    DatasetNotFoundError,
    DatasetStorageError,
)

LOGGER = logging.getLogger(__name__)


class IndicatorResponse(BaseModel):
    """Describe a demonstration indicator, not a real NHS measurement.

    Attributes:
        name: Identifier for the example indicator.
        value: Non-negative demonstration value.
        unit: Units used by the demonstration.
        data_source: Explicit label distinguishing demonstration from real data.
    """

    model_config = ConfigDict(extra="forbid")

    name: str = Field(description="Name of the demonstration indicator.")
    value: int = Field(ge=0, description="Synthetic value; not real NHS data.")
    unit: str = Field(description="Demonstration units, not a clinical measure.")
    data_source: Literal["demonstration"] = Field(
        description="This endpoint serves demonstration data only."
    )


app = FastAPI(
    title="Squad NHS API",
    version="0.1.0",
    description=(
        "Published monthly MSitAE A&E attendance and emergency admission data. "
        "Attendance performance and decision-to-admit delays use different clocks. "
        "The separate demonstration endpoint remains synthetic, not real NHS data."
    ),
)
app.include_router(router)


@app.exception_handler(DatasetError)
async def handle_dataset_error(_request: Request, error: DatasetError) -> JSONResponse:
    """Map explicit dataset failures to safe HTTP responses and server logs.

    Args:
        _request: Request associated with the failure.
        error: Dataset lookup, storage or data-contract error.

    Returns:
        A 404 for an unregistered month, 503 for storage failure or 500 for bad data.
    """
    if isinstance(error, DatasetNotFoundError):
        return JSONResponse(status_code=404, content={"detail": str(error)})
    LOGGER.error("Dataset request failed: %s", error, exc_info=error)
    if isinstance(error, DatasetStorageError):
        return JSONResponse(
            status_code=503, content={"detail": "Dataset storage is unavailable."}
        )
    return JSONResponse(status_code=500, content={"detail": "Dataset data is invalid."})


@app.get(
    "/api/v1/demo/indicator",
    response_model=IndicatorResponse,
    tags=["Demonstration"],
    summary="Get a demonstration indicator",
    description=(
        "Return a fixed synthetic indicator without calling an external service. "
        "The response is demonstration data, not real NHS data."
    ),
)
def get_demo_indicator() -> IndicatorResponse:
    """Return the fixed demonstration indicator.

    Returns:
        A typed indicator explicitly labelled as demonstration data.
    """
    return IndicatorResponse(
        name="example_indicator",
        value=42,
        unit="example units",
        data_source="demonstration",
    )
