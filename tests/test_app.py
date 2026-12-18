"""Verify demonstration behavior and the generated API documentation."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from squad_nhs_api.app import app


@pytest.fixture(name="client")
def api_client() -> Iterator[TestClient]:
    """Provide a client with the application's lifecycle managed.

    Yields:
        A client for making requests without a network service.
    """
    with TestClient(app) as test_client:
        yield test_client


def test_demo_indicator(client: TestClient) -> None:
    """Return deterministic, explicitly labelled demonstration data."""
    response = client.get("/api/v1/demo/indicator")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    assert response.json() == {
        "name": "example_indicator",
        "value": 42,
        "unit": "example units",
        "data_source": "demonstration",
    }


def test_openapi_contract(client: TestClient) -> None:
    """Publish the endpoint's typed response and demonstration constraints."""
    response = client.get("/openapi.json")

    assert response.status_code == 200
    document = response.json()
    operation = document["paths"]["/api/v1/demo/indicator"]["get"]
    schema = operation["responses"]["200"]["content"]["application/json"]["schema"]
    assert schema["$ref"] == "#/components/schemas/IndicatorResponse"
    model = document["components"]["schemas"]["IndicatorResponse"]
    assert set(model["required"]) == {"name", "value", "unit", "data_source"}
    assert model["properties"]["value"]["type"] == "integer"
    assert model["properties"]["value"]["minimum"] == 0
    assert model["properties"]["data_source"]["const"] == "demonstration"
    assert model["additionalProperties"] is False


def test_swagger_ui(client: TestClient) -> None:
    """Serve Swagger UI configured to load this application's OpenAPI schema."""
    response = client.get("/docs")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "SwaggerUIBundle" in response.text
    assert "url: '/openapi.json'" in response.text


def test_unknown_endpoint(client: TestClient) -> None:
    """Keep nonexistent routes distinct from successful demonstration responses."""
    response = client.get("/api/v1/unknown")

    assert response.status_code == 404
    assert response.json() == {"detail": "Not Found"}
