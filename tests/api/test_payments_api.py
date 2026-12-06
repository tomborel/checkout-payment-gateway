import json
import uuid

import httpx
import pytest
from fastapi import FastAPI
from tests.fakes import FakeBank, RecordingRepository
from tests.payloads import make_payload

from payment_gateway.dependencies import get_bank_client
from payment_gateway.schemas.bank import BankRequest, BankResponse

PAN = "2222405343248877"
CVV = "947"


def assert_no_card_data(response: httpx.Response, pan: str = PAN, cvv: str = CVV) -> None:
    assert pan not in response.text
    # The payment id is random hex, so look for the CVV in everything except the id.
    body = response.json()
    rest = {key: value for key, value in body.items() if key != "id"}
    assert cvv not in str(rest)
    assert "cvv" not in body
    assert "card_number" not in body


# --- PLAN: 201 for Authorized and Declined; SPEC: response fields ---------


@pytest.mark.parametrize(
    ("card_number", "status"),
    [
        pytest.param("2222405343248877", "Authorized", id="odd-ending-authorized"),
        pytest.param("2222405343248878", "Declined", id="even-ending-declined"),
    ],
)
async def test_post_returns_201_for_both_outcomes_with_the_full_body(
    client: httpx.AsyncClient, card_number: str, status: str
) -> None:
    response = await client.post("/payments", json=make_payload(card_number=card_number))

    assert response.status_code == 201
    body = response.json()
    assert body == {
        "id": body["id"],
        "status": status,
        "card_number_last_four": card_number[-4:],
        "expiry_month": 4,
        "expiry_year": 2030,
        "currency": "GBP",
        "amount": 100,
    }
    uuid.UUID(body["id"])


async def test_post_then_get_round_trip(client: httpx.AsyncClient) -> None:
    created = (await client.post("/payments", json=make_payload())).json()

    response = await client.get(f"/payments/{created['id']}")

    assert response.status_code == 200
    assert response.json() == created


async def test_get_unknown_id_returns_404(client: httpx.AsyncClient) -> None:
    response = await client.get(f"/payments/{uuid.uuid4()}")

    assert response.status_code == 404
    assert response.json() == {"message": "Payment not found"}


async def test_get_malformed_id_returns_404_without_echoing_it(client: httpx.AsyncClient) -> None:
    response = await client.get("/payments/not-a-uuid-zzz")

    assert response.status_code == 404
    assert response.json() == {"message": "Payment not found"}


# --- PLAN: 400 Rejected ---------------------------------------------------


async def test_invalid_request_returns_400_listing_every_error_without_input(
    client: httpx.AsyncClient, bank: FakeBank, repo: RecordingRepository
) -> None:
    payload = make_payload(card_number="badcard99887766", cvv="x7q")

    response = await client.post("/payments", json=payload)

    assert response.status_code == 400
    body = response.json()
    assert body["status"] == "Rejected"
    assert {error["field"] for error in body["errors"]} == {"card_number", "cvv"}
    assert all(set(error) == {"field", "message"} for error in body["errors"])
    assert "badcard99887766" not in response.text
    assert "x7q" not in response.text
    assert bank.calls == []
    assert repo.added == []


async def test_expired_card_returns_400_in_the_same_shape(
    client: httpx.AsyncClient, bank: FakeBank, repo: RecordingRepository
) -> None:
    response = await client.post("/payments", json=make_payload(expiry_month=5, expiry_year=2026))

    assert response.status_code == 400
    assert response.json() == {
        "status": "Rejected",
        "errors": [{"field": "expiry_year", "message": "Card expiry date must be in the future"}],
    }
    assert bank.calls == []
    assert repo.added == []


# --- PLAN: 502 when the bank is unavailable -------------------------------


async def test_bank_unavailable_returns_502_and_nothing_is_stored(
    client: httpx.AsyncClient, repo: RecordingRepository
) -> None:
    # A card ending in 0 is the simulator's 503 case.
    response = await client.post("/payments", json=make_payload(card_number="2222405343248870"))

    assert response.status_code == 502
    assert list(response.json()) == ["message"]
    assert repo.added == []


class ExplodingBank:
    async def authorize(self, request: BankRequest) -> BankResponse:
        raise RuntimeError("secret internal detail 2222405343248877")


async def test_unexpected_error_returns_500_without_internals(
    app: FastAPI, client: httpx.AsyncClient
) -> None:
    app.dependency_overrides[get_bank_client] = ExplodingBank

    response = await client.post("/payments", json=make_payload())

    assert response.status_code == 500
    assert response.json() == {"message": "Internal server error"}
    assert "secret" not in response.text
    assert PAN not in response.text


# --- PLAN: malformed requests get a clean 4xx -----------------------------


async def test_extra_fields_are_rejected_with_400(client: httpx.AsyncClient) -> None:
    response = await client.post("/payments", json=make_payload(nickname="mine"))

    assert response.status_code == 400
    body = response.json()
    assert body["status"] == "Rejected"
    assert [error["field"] for error in body["errors"]] == ["nickname"]


async def test_malformed_json_is_rejected_with_400(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/payments",
        content=b'{"card_number": "2222405343248877", "cvv": ',
        headers={"content-type": "application/json"},
    )

    assert response.status_code == 400
    assert response.json()["status"] == "Rejected"
    assert PAN not in response.text


async def test_wrong_content_type_is_rejected_with_400(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/payments",
        content=json.dumps(make_payload()),
        headers={"content-type": "text/plain"},
    )

    assert response.status_code == 400
    assert response.json()["status"] == "Rejected"
    assert PAN not in response.text


# --- SPEC: the gateway never returns a full card number or the CVV --------


async def test_full_card_number_and_cvv_appear_in_no_response(
    client: httpx.AsyncClient,
) -> None:
    valid = make_payload(cvv=CVV)
    created = await client.post("/payments", json=valid)
    responses = [
        created,
        await client.get(f"/payments/{created.json()['id']}"),
        await client.post("/payments", json=make_payload(cvv=CVV, amount=0)),
        await client.post(
            "/payments", json=make_payload(cvv=CVV, expiry_year=2026, expiry_month=5)
        ),
        await client.post("/payments", json=make_payload(cvv=CVV, nickname="x")),
        await client.post("/payments", json=make_payload(cvv=CVV, card_number=PAN[:-1] + "0")),
        await client.post(
            "/payments",
            content=json.dumps(valid),
            headers={"content-type": "text/plain"},
        ),
        await client.post(
            "/payments",
            content=json.dumps(valid)[:-10],
            headers={"content-type": "application/json"},
        ),
    ]

    assert [r.status_code for r in responses] == [201, 200, 400, 400, 400, 502, 400, 400]
    for response in responses:
        assert_no_card_data(response)
        assert PAN[:-1] + "0" not in response.text


# --- the documented API ---------------------------------------------------


async def test_docs_describe_every_outcome_and_no_unused_422(client: httpx.AsyncClient) -> None:
    schema = (await client.get("/openapi.json")).json()

    post = schema["paths"]["/payments"]["post"]["responses"]
    get = schema["paths"]["/payments/{payment_id}"]["get"]["responses"]
    assert {"201", "400", "502", "500"} <= set(post)
    assert {"200", "404", "500"} <= set(get)
    assert post["400"]["content"]["application/json"]["schema"]["$ref"].endswith("/ErrorResponse")
    assert not any(
        "422" in operation["responses"]
        for path_item in schema["paths"].values()
        for operation in path_item.values()
    )
    assert "HTTPValidationError" not in schema["components"]["schemas"]
