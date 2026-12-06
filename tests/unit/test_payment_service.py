"""Phase 5: PaymentService with a FakeBank, a FakeClock and a recording repository."""

import uuid
from datetime import datetime

import pytest
from tests.fakes import FakeBank, FakeClock, RecordingRepository, utc
from tests.payloads import PayloadFactory

from payment_gateway.domain.errors import (
    BankUnavailableError,
    PaymentNotFoundError,
    PaymentRejectedError,
)
from payment_gateway.domain.models import PaymentStatus
from payment_gateway.schemas.payments import PostPaymentRequest
from payment_gateway.services.payments import PaymentService

NOW = utc(2026, 6, 15)  # the fixed "today" for these tests


@pytest.fixture
def bank() -> FakeBank:
    return FakeBank()


@pytest.fixture
def repo() -> RecordingRepository:
    return RecordingRepository()


def make_service(bank: FakeBank, repo: RecordingRepository, now: datetime = NOW) -> PaymentService:
    return PaymentService(bank=bank, repo=repo, clock=FakeClock(now))


def request_with(make_payload: PayloadFactory, **overrides: object) -> PostPaymentRequest:
    return PostPaymentRequest.model_validate(make_payload(**overrides))


async def test_authorized_payment_is_stored(
    bank: FakeBank, repo: RecordingRepository, make_payload: PayloadFactory
) -> None:
    payment = await make_service(bank, repo).process(request_with(make_payload))

    assert payment.status is PaymentStatus.AUTHORIZED
    assert len(bank.calls) == 1
    assert repo.get(payment.id) == payment


async def test_declined_payment_is_stored(
    repo: RecordingRepository, make_payload: PayloadFactory
) -> None:
    bank = FakeBank(authorized=False)

    payment = await make_service(bank, repo).process(request_with(make_payload))

    assert payment.status is PaymentStatus.DECLINED
    assert repo.get(payment.id) == payment


async def test_bank_unavailable_stores_nothing_and_is_not_a_decline(
    repo: RecordingRepository, make_payload: PayloadFactory
) -> None:
    bank = FakeBank(unavailable=True)

    with pytest.raises(BankUnavailableError):
        await make_service(bank, repo).process(request_with(make_payload))

    assert repo.added == []


async def test_expired_card_is_rejected_before_calling_the_bank(
    bank: FakeBank, repo: RecordingRepository, make_payload: PayloadFactory
) -> None:
    expired = request_with(make_payload, expiry_month=5, expiry_year=2026)

    with pytest.raises(PaymentRejectedError) as exc_info:
        await make_service(bank, repo).process(expired)

    assert exc_info.value.field == "expiry_year"
    assert bank.calls == []
    assert repo.added == []


async def test_card_expiring_this_month_is_accepted(
    bank: FakeBank, repo: RecordingRepository, make_payload: PayloadFactory
) -> None:
    this_month = request_with(make_payload, expiry_month=6, expiry_year=2026)

    payment = await make_service(bank, repo).process(this_month)

    assert payment.status is PaymentStatus.AUTHORIZED


@pytest.mark.parametrize(
    ("today", "accepted"),
    [
        pytest.param(utc(2026, 12, 31), True, id="last-day-of-december-still-valid"),
        pytest.param(utc(2027, 1, 1), False, id="january-first-is-expired"),
    ],
)
async def test_december_to_january_rollover(
    bank: FakeBank,
    repo: RecordingRepository,
    make_payload: PayloadFactory,
    today: datetime,
    accepted: bool,
) -> None:
    december_card = request_with(make_payload, expiry_month=12, expiry_year=2026)
    service = make_service(bank, repo, now=today)

    if accepted:
        await service.process(december_card)
        assert len(bank.calls) == 1
    else:
        with pytest.raises(PaymentRejectedError):
            await service.process(december_card)
        assert bank.calls == []


@pytest.mark.parametrize(
    ("card_number", "last_four"),
    [
        pytest.param("2222405343248877", "8877", id="plain"),
        pytest.param("0000111122220042", "0042", id="leading-zeros"),
    ],
)
async def test_only_the_last_four_digits_are_kept(
    bank: FakeBank,
    repo: RecordingRepository,
    make_payload: PayloadFactory,
    card_number: str,
    last_four: str,
) -> None:
    payment = await make_service(bank, repo).process(
        request_with(make_payload, card_number=card_number)
    )

    assert payment.last_four == last_four


async def test_get_returns_a_stored_payment(
    bank: FakeBank, repo: RecordingRepository, make_payload: PayloadFactory
) -> None:
    service = make_service(bank, repo)
    payment = await service.process(request_with(make_payload))

    assert service.get(payment.id) == payment


def test_get_unknown_payment_raises_not_found(bank: FakeBank, repo: RecordingRepository) -> None:
    with pytest.raises(PaymentNotFoundError):
        make_service(bank, repo).get(uuid.uuid4())
