import uuid
from collections.abc import Callable
from typing import Any

from payment_gateway.domain.models import Currency, Payment, PaymentStatus

PayloadFactory = Callable[..., dict[str, object]]


def make_payload(**overrides: object) -> dict[str, object]:
    """A valid POST /payments body; keyword arguments override individual fields.

    The PAN ends in an odd digit, which the bank simulator authorizes.
    """
    payload: dict[str, object] = {
        "card_number": "2222405343248877",
        "expiry_month": 4,
        "expiry_year": 2030,
        "currency": "GBP",
        "amount": 100,
        "cvv": "123",
    }
    return {**payload, **overrides}


def make_payment(**overrides: Any) -> Payment:
    """A stored Payment; keyword arguments override individual fields."""
    fields: dict[str, Any] = {
        "id": uuid.uuid4(),
        "status": PaymentStatus.AUTHORIZED,
        "last_four": "8877",
        "expiry_month": 4,
        "expiry_year": 2030,
        "currency": Currency.GBP,
        "amount": 100,
    }
    return Payment(**{**fields, **overrides})
