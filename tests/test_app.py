"""Phase 1 smoke tests: the factory builds an app and the lifespan manages the bank client."""

import httpx
from fastapi.testclient import TestClient

from payment_gateway.config import Settings
from payment_gateway.main import create_app


def test_ping_returns_app_name() -> None:
    app = create_app(Settings())

    with TestClient(app) as client:
        response = client.get("/")

    assert response.status_code == 200
    assert response.json() == {"app": "payment-gateway-api"}


def test_openapi_schema_is_served() -> None:
    app = create_app(Settings())

    with TestClient(app) as client:
        response = client.get("/openapi.json")

    assert response.status_code == 200
    assert response.json()["info"]["title"] == "Payment Gateway"


def test_lifespan_creates_and_closes_shared_http_client() -> None:
    app = create_app(Settings())

    with TestClient(app):
        http_client = app.state.http_client
        assert isinstance(http_client, httpx.AsyncClient)
        assert not http_client.is_closed

    assert http_client.is_closed
