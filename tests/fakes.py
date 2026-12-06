"""Hand-written fakes: plain classes, no mocking library."""

from datetime import UTC, datetime

from payment_gateway.domain.errors import BankUnavailableError
from payment_gateway.domain.models import Payment
from payment_gateway.repositories.payments import InMemoryPaymentRepository
from payment_gateway.schemas.bank import BankRequest, BankResponse


class FakeBank:
    """Mimics the bank simulator by default, decided by the card's last digit:
    odd authorizes, even declines, 0 is unavailable (503).

    Set `authorized` or `unavailable` to force an outcome regardless of the card.
    """

    def __init__(self, *, authorized: bool | None = None, unavailable: bool | None = None) -> None:
        self.authorized = authorized
        self.unavailable = unavailable
        self.calls: list[BankRequest] = []

    async def authorize(self, request: BankRequest) -> BankResponse:
        self.calls.append(request)
        last_digit = int(request.card_number[-1])
        unavailable = self.unavailable if self.unavailable is not None else last_digit == 0
        if unavailable:
            raise BankUnavailableError
        authorized = self.authorized if self.authorized is not None else last_digit % 2 == 1
        return BankResponse(
            authorized=authorized,
            authorization_code="auth-code" if authorized else "",
        )


class FakeClock:
    def __init__(self, now: datetime) -> None:
        self._now = now

    def now(self) -> datetime:
        return self._now


def utc(year: int, month: int, day: int) -> datetime:
    return datetime(year, month, day, tzinfo=UTC)


class RecordingRepository(InMemoryPaymentRepository):
    """The real in-memory repository, plus a record of what was added."""

    def __init__(self) -> None:
        super().__init__()
        self.added: list[Payment] = []

    def add(self, payment: Payment) -> None:
        self.added.append(payment)
        super().add(payment)
