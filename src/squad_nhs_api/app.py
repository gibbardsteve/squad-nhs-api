"""Define the FastAPI application and deterministic demonstration endpoint."""

from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict, Field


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
        "Framework for future publicly available data services. "
        "The example endpoint returns deterministic demonstration data, "
        "not real NHS data."
    ),
)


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
