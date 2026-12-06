"""Wire format of the acquiring bank (snake_case, expiry as MM/YYYY)."""

from typing import Self

from pydantic import BaseModel

from payment_gateway.schemas.payments import PostPaymentRequest


class BankRequest(BaseModel):
    card_number: str
    expiry_date: str
    currency: str
    amount: int
    cvv: str

    @classmethod
    def from_payment(cls, request: PostPaymentRequest) -> Self:
        return cls(
            card_number=request.card_number,
            expiry_date=f"{request.expiry_month:02d}/{request.expiry_year}",
            currency=request.currency.value,
            amount=request.amount,
            cvv=request.cvv,
        )


class BankResponse(BaseModel):
    authorized: bool
    authorization_code: str | None = None
