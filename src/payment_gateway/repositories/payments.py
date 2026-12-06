import uuid
from typing import Protocol

from payment_gateway.domain.models import Payment


class PaymentRepository(Protocol):
    def add(self, payment: Payment) -> None: ...

    def get(self, payment_id: uuid.UUID) -> Payment | None: ...


class InMemoryPaymentRepository:
    """Dict-backed store. Safe without locks: methods never await, and the app runs on a single
    event loop, so each call completes before another request can interleave. Not shared across
    worker processes, and lost on restart.
    """

    def __init__(self) -> None:
        self._payments: dict[uuid.UUID, Payment] = {}

    def add(self, payment: Payment) -> None:
        self._payments[payment.id] = payment

    def get(self, payment_id: uuid.UUID) -> Payment | None:
        return self._payments.get(payment_id)
