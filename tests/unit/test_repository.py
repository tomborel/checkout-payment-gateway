"""Phase 3: in-memory repository, Payment domain type, clock and singleton wiring."""

import dataclasses
import uuid
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from starlette.requests import Request
from tests.payloads import make_payment

from payment_gateway.clock import SystemClock
from payment_gateway.config import Settings
from payment_gateway.dependencies import get_payment_repository
from payment_gateway.domain.models import Payment, PaymentStatus
from payment_gateway.main import create_app
from payment_gateway.repositories.payments import InMemoryPaymentRepository


def test_added_payment_can_be_retrieved() -> None:
    repo = InMemoryPaymentRepository()
    payment = make_payment(status=PaymentStatus.DECLINED, last_four="0001")

    repo.add(payment)

    assert repo.get(payment.id) == payment


def test_unknown_id_returns_none() -> None:
    repo = InMemoryPaymentRepository()
    repo.add(make_payment())

    assert repo.get(uuid.uuid4()) is None


def test_each_payment_is_retrievable_by_its_own_id() -> None:
    repo = InMemoryPaymentRepository()
    first = make_payment(last_four="1111")
    second = make_payment(last_four="2222")

    repo.add(first)
    repo.add(second)

    assert repo.get(first.id) == first
    assert repo.get(second.id) == second


def test_payment_holds_no_full_card_number_or_cvv() -> None:
    field_names = {field.name for field in dataclasses.fields(Payment)}

    assert field_names == {
        "id",
        "status",
        "last_four",
        "expiry_month",
        "expiry_year",
        "currency",
        "amount",
    }


def test_system_clock_returns_timezone_aware_utc_time() -> None:
    before = datetime.now(UTC)

    now = SystemClock().now()

    assert now.utcoffset() == timedelta(0)
    assert before <= now <= datetime.now(UTC)


def test_repository_is_a_process_wide_singleton() -> None:
    app = create_app(Settings())

    with TestClient(app):
        request = Request({"type": "http", "app": app})
        first = get_payment_repository(request)
        second = get_payment_repository(request)

        assert first is second
        assert first is app.state.payment_repository
