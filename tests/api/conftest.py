from collections.abc import AsyncIterator

import httpx
import pytest
from fastapi import FastAPI
from tests.fakes import FakeBank, FakeClock, RecordingRepository, utc

from payment_gateway.config import Settings
from payment_gateway.dependencies import get_bank_client, get_clock, get_payment_repository
from payment_gateway.main import create_app


@pytest.fixture
def bank() -> FakeBank:
    return FakeBank()


@pytest.fixture
def repo() -> RecordingRepository:
    return RecordingRepository()


@pytest.fixture
def app(bank: FakeBank, repo: RecordingRepository) -> FastAPI:
    """The real app with the bank, clock and repository swapped for fakes.

    The lifespan does not run under ASGITransport, so the overrides must cover every dependency
    that would otherwise read from app.state.
    """
    app = create_app(Settings())
    app.dependency_overrides[get_bank_client] = lambda: bank
    app.dependency_overrides[get_payment_repository] = lambda: repo
    app.dependency_overrides[get_clock] = lambda: FakeClock(utc(2026, 6, 15))
    return app


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    # raise_app_exceptions=False lets the catch-all 500 handler be observed as a response.
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        yield http
