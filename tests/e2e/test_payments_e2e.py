"""End-to-end tests against the running stack (`make up`): real API, real bank simulator.

Run with `make test-e2e`. Set PAYMENT_GATEWAY_E2E_URL to target another host.
"""

import os
from collections.abc import Iterator

import httpx
import pytest
from tests.payloads import make_payload

pytestmark = pytest.mark.e2e

BASE_URL = os.environ.get("PAYMENT_GATEWAY_E2E_URL", "http://localhost:8000")
AUTHORIZED_PAN = "2222405343248877"  # odd last digit
DECLINED_PAN = "2222405343248112"  # even last digit
BANK_DOWN_PAN = "2222405343248870"  # last digit 0
CVV = "947"


@pytest.fixture(scope="module")
def api() -> Iterator[httpx.Client]:
    with httpx.Client(base_url=BASE_URL, timeout=10) as client:
        try:
            client.get("/")
        except httpx.TransportError:
            pytest.skip(f"Stack not reachable at {BASE_URL}; run `make up` first")
        yield client


def test_authorized_payment_can_be_retrieved(api: httpx.Client) -> None:
    created = api.post("/payments", json=make_payload(card_number=AUTHORIZED_PAN, cvv=CVV))

    assert created.status_code == 201
    body = created.json()
    assert body["status"] == "Authorized"
    assert body["card_number_last_four"] == "8877"
    assert (body["expiry_month"], body["expiry_year"]) == (4, 2030)
    assert (body["currency"], body["amount"]) == ("GBP", 100)

    fetched = api.get(f"/payments/{body['id']}")
    assert fetched.status_code == 200
    assert fetched.json() == body


def test_declined_payment_is_stored_and_retrievable(api: httpx.Client) -> None:
    created = api.post("/payments", json=make_payload(card_number=DECLINED_PAN))

    assert created.status_code == 201
    assert created.json()["status"] == "Declined"
    assert created.json()["card_number_last_four"] == "8112"
    assert api.get(f"/payments/{created.json()['id']}").json() == created.json()


def test_bank_outage_returns_502(api: httpx.Client) -> None:
    response = api.post("/payments", json=make_payload(card_number=BANK_DOWN_PAN))

    assert response.status_code == 502


def test_invalid_request_is_rejected_without_leaking_card_data(api: httpx.Client) -> None:
    response = api.post("/payments", json=make_payload(card_number="1234", cvv=CVV))

    assert response.status_code == 400
    body = response.json()
    assert body["status"] == "Rejected"
    assert [error["field"] for error in body["errors"]] == ["card_number"]
    assert CVV not in response.text


def test_unknown_payment_returns_404(api: httpx.Client) -> None:
    response = api.get("/payments/00000000-0000-4000-8000-000000000000")

    assert response.status_code == 404
