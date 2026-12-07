"""Phase 4: HttpxBankClient against a respx-mocked bank. No network."""

import json
from collections.abc import AsyncIterator

import httpx
import pytest
import respx
from tests.payloads import make_payload

from payment_gateway.clients.bank import HttpxBankClient
from payment_gateway.domain.errors import BankRejectedRequestError, BankUnavailableError
from payment_gateway.schemas.bank import BankRequest, BankResponse
from payment_gateway.schemas.payments import PostPaymentRequest

BANK_URL = "http://bank.test:8080"


@pytest.fixture
async def bank() -> AsyncIterator[HttpxBankClient]:
    async with httpx.AsyncClient() as http:
        yield HttpxBankClient(http, BANK_URL)


def bank_request() -> BankRequest:
    return BankRequest.from_payment(PostPaymentRequest.model_validate(make_payload()))


async def test_authorized(bank: HttpxBankClient, respx_mock: respx.MockRouter) -> None:
    respx_mock.post(f"{BANK_URL}/payments").respond(
        200, json={"authorized": True, "authorization_code": "auth-123"}
    )

    response = await bank.authorize(bank_request())

    assert response == BankResponse(authorized=True, authorization_code="auth-123")


async def test_declined(bank: HttpxBankClient, respx_mock: respx.MockRouter) -> None:
    respx_mock.post(f"{BANK_URL}/payments").respond(
        200, json={"authorized": False, "authorization_code": ""}
    )

    response = await bank.authorize(bank_request())

    assert response.authorized is False


async def test_503_raises_bank_unavailable(
    bank: HttpxBankClient, respx_mock: respx.MockRouter
) -> None:
    respx_mock.post(f"{BANK_URL}/payments").respond(503, json={})

    with pytest.raises(BankUnavailableError):
        await bank.authorize(bank_request())


async def test_400_raises_bank_rejected_request_not_unavailable(
    bank: HttpxBankClient, respx_mock: respx.MockRouter
) -> None:
    respx_mock.post(f"{BANK_URL}/payments").respond(400, json={})

    with pytest.raises(BankRejectedRequestError):
        await bank.authorize(bank_request())


async def test_timeout_raises_bank_unavailable(
    bank: HttpxBankClient, respx_mock: respx.MockRouter
) -> None:
    respx_mock.post(f"{BANK_URL}/payments").mock(side_effect=httpx.ReadTimeout("slow"))

    with pytest.raises(BankUnavailableError):
        await bank.authorize(bank_request())


async def test_request_body_matches_the_bank_contract(
    bank: HttpxBankClient, respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.post(f"{BANK_URL}/payments").respond(
        200, json={"authorized": True, "authorization_code": "x"}
    )

    await bank.authorize(bank_request())

    assert json.loads(route.calls.last.request.content) == {
        "card_number": "2222405343248877",
        "expiry_date": "04/2030",  # MM/YYYY, month zero-padded
        "currency": "GBP",
        "amount": 100,
        "cvv": "123",
    }
