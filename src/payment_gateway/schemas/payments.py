"""HTTP-facing schemas for the payments API.

Validation here is purely structural. Anything that needs the clock (is the card expired?)
is checked in the service, so it can be tested without freezing global time.
"""

import uuid
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StrictInt

from payment_gateway.domain.models import Currency, Payment, PaymentStatus

CardNumber = Annotated[str, Field(pattern=r"^[0-9]{14,19}$")]
Cvv = Annotated[str, Field(pattern=r"^[0-9]{3,4}$")]
ExpiryMonth = Annotated[StrictInt, Field(ge=1, le=12)]
Amount = Annotated[StrictInt, Field(gt=0)]


class PostPaymentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)

    card_number: CardNumber
    expiry_month: ExpiryMonth
    expiry_year: StrictInt
    currency: Currency
    amount: Amount
    cvv: Cvv


class PaymentResponse(BaseModel):
    id: uuid.UUID
    status: PaymentStatus
    card_number_last_four: Annotated[str, Field(pattern=r"^[0-9]{4}$")]
    expiry_month: int
    expiry_year: int
    currency: Currency
    amount: int

    @classmethod
    def from_payment(cls, payment: Payment) -> Self:
        return cls(
            id=payment.id,
            status=payment.status,
            card_number_last_four=payment.last_four,
            expiry_month=payment.expiry_month,
            expiry_year=payment.expiry_year,
            currency=payment.currency,
            amount=payment.amount,
        )


class ErrorDetail(BaseModel):
    field: str
    message: str


class ErrorResponse(BaseModel):
    status: Literal[PaymentStatus.REJECTED] = PaymentStatus.REJECTED
    errors: list[ErrorDetail]


class MessageResponse(BaseModel):
    message: str
