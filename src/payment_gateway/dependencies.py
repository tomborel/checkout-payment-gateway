from typing import Annotated

from fastapi import Depends, Request

from payment_gateway.clients.bank import AcquiringBank, HttpxBankClient
from payment_gateway.clock import Clock, SystemClock
from payment_gateway.config import Settings
from payment_gateway.repositories.payments import PaymentRepository
from payment_gateway.services.payments import PaymentService


def get_payment_repository(request: Request) -> PaymentRepository:
    """The process-wide repository created in the lifespan; never a new one per request."""
    repository: PaymentRepository = request.app.state.payment_repository
    return repository


def get_clock() -> Clock:
    return SystemClock()


def get_bank_client(request: Request) -> AcquiringBank:
    """A thin wrapper over the shared httpx client created in the lifespan."""
    settings: Settings = request.app.state.settings
    return HttpxBankClient(
        request.app.state.http_client,
        str(settings.bank_base_url),
        settings.bank_timeout_seconds,
    )


PaymentRepositoryDep = Annotated[PaymentRepository, Depends(get_payment_repository)]
ClockDep = Annotated[Clock, Depends(get_clock)]
BankDep = Annotated[AcquiringBank, Depends(get_bank_client)]


def get_payment_service(
    bank: BankDep, repo: PaymentRepositoryDep, clock: ClockDep
) -> PaymentService:
    return PaymentService(bank=bank, repo=repo, clock=clock)


PaymentServiceDep = Annotated[PaymentService, Depends(get_payment_service)]
