import uuid
from dataclasses import dataclass
from enum import StrEnum


class PaymentStatus(StrEnum):
    AUTHORIZED = "Authorized"
    DECLINED = "Declined"
    REJECTED = "Rejected"


class Currency(StrEnum):
    """Supported ISO 4217 codes. Hard-coded on purpose; matching is exact and case-sensitive."""

    USD = "USD"
    GBP = "GBP"
    EUR = "EUR"


@dataclass(frozen=True)
class Payment:
    """A processed payment as stored. Only the last four card digits are ever kept."""

    id: uuid.UUID
    status: PaymentStatus
    last_four: str
    expiry_month: int
    expiry_year: int
    currency: Currency
    amount: int
