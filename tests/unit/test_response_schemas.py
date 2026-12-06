"""Response schemas.

SPEC: a response carries id, status, last four card digits, expiry month/year, currency, amount.
SPEC: the gateway must never return a full card number (compliance risk), only the last four.
PLAN: status "Rejected" exists for validation failures (400); the bank only produces the other two.
"""

import uuid

import pytest
from pydantic import ValidationError

from payment_gateway.domain.models import Currency, PaymentStatus
from payment_gateway.schemas.payments import ErrorDetail, ErrorResponse, PaymentResponse


def test_payment_response_serialises_expected_fields() -> None:
    payment_id = uuid.uuid4()

    response = PaymentResponse(
        id=payment_id,
        status=PaymentStatus.AUTHORIZED,
        card_number_last_four="8877",
        expiry_month=4,
        expiry_year=2030,
        currency=Currency.GBP,
        amount=100,
    )

    assert response.model_dump(mode="json") == {
        "id": str(payment_id),
        "status": "Authorized",
        "card_number_last_four": "8877",
        "expiry_month": 4,
        "expiry_year": 2030,
        "currency": "GBP",
        "amount": 100,
    }


@pytest.mark.parametrize("last_four", ["887", "88777", "abcd", ""])
def test_last_four_must_be_exactly_four_digits(last_four: str) -> None:
    with pytest.raises(ValidationError):
        PaymentResponse(
            id=uuid.uuid4(),
            status=PaymentStatus.DECLINED,
            card_number_last_four=last_four,
            expiry_month=4,
            expiry_year=2030,
            currency=Currency.GBP,
            amount=100,
        )


def test_payment_statuses_use_the_spec_wording() -> None:
    assert [status.value for status in PaymentStatus] == ["Authorized", "Declined", "Rejected"]


def test_error_response_defaults_to_rejected() -> None:
    body = ErrorResponse(errors=[ErrorDetail(field="cvv", message="Invalid CVV")])

    assert body.model_dump(mode="json") == {
        "status": "Rejected",
        "errors": [{"field": "cvv", "message": "Invalid CVV"}],
    }
