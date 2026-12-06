import uuid

from payment_gateway.clients.bank import AcquiringBank
from payment_gateway.clock import Clock
from payment_gateway.domain.errors import PaymentNotFoundError, PaymentRejectedError
from payment_gateway.domain.models import Payment, PaymentStatus
from payment_gateway.repositories.payments import PaymentRepository
from payment_gateway.schemas.bank import BankRequest
from payment_gateway.schemas.payments import PostPaymentRequest


class PaymentService:
    def __init__(self, bank: AcquiringBank, repo: PaymentRepository, clock: Clock) -> None:
        self._bank = bank
        self._repo = repo
        self._clock = clock

    async def process(self, request: PostPaymentRequest) -> Payment:
        """Rejected requests never reach the bank and are never stored. A bank outage stores
        nothing and propagates BankUnavailableError, so it is never reported as Declined.
        """
        self._ensure_not_expired(request)

        bank_response = await self._bank.authorize(BankRequest.from_payment(request))

        payment = Payment(
            id=uuid.uuid4(),
            status=PaymentStatus.AUTHORIZED if bank_response.authorized else PaymentStatus.DECLINED,
            last_four=request.card_number[-4:],  # the full PAN is never kept
            expiry_month=request.expiry_month,
            expiry_year=request.expiry_year,
            currency=request.currency,
            amount=request.amount,
        )
        self._repo.add(payment)
        return payment

    def get(self, payment_id: uuid.UUID) -> Payment:
        payment = self._repo.get(payment_id)
        if payment is None:
            raise PaymentNotFoundError
        return payment

    def _ensure_not_expired(self, request: PostPaymentRequest) -> None:
        now = self._clock.now()
        # A card is valid through the end of its expiry month, so the current month passes.
        if (request.expiry_year, request.expiry_month) < (now.year, now.month):
            raise PaymentRejectedError("expiry_year", "Card expiry date must be in the future")
