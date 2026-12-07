import logging
from http import HTTPStatus
from typing import Protocol

import httpx
from pydantic import ValidationError

from payment_gateway.domain.errors import BankRejectedRequestError, BankUnavailableError
from payment_gateway.schemas.bank import BankRequest, BankResponse

logger = logging.getLogger(__name__)


class AcquiringBank(Protocol):
    async def authorize(self, request: BankRequest) -> BankResponse: ...


class HttpxBankClient:
    """Talks to the acquiring bank over HTTP.

    There are deliberately no retries on the payment POST. It is not idempotent: if the first
    attempt timed out, the bank may still have processed it, and a retry could charge the card
    twice. Retrying safely needs idempotency keys, which the bank contract does not offer.

    Nothing here logs the request or response body, so no card data reaches the logs.
    """

    def __init__(self, http: httpx.AsyncClient, base_url: str, timeout: float = 5.0) -> None:
        self._http = http
        self._url = f"{base_url.rstrip('/')}/payments"
        self._timeout = timeout

    async def authorize(self, request: BankRequest) -> BankResponse:
        try:
            response = await self._http.post(
                self._url, json=request.model_dump(mode="json"), timeout=self._timeout
            )
        except httpx.HTTPError as exc:  # timeouts and connection errors
            logger.warning("Bank request failed: %s", type(exc).__name__)
            raise BankUnavailableError from exc

        if response.status_code != HTTPStatus.OK:
            if response.status_code == HTTPStatus.BAD_REQUEST:
                logger.error("Bank returned 400: the gateway sent a request the bank rejects")
                raise BankRejectedRequestError
            logger.warning("Bank returned status %s", response.status_code)
            raise BankUnavailableError

        try:
            return BankResponse.model_validate_json(response.content)
        except ValidationError as exc:
            logger.warning("Bank returned an unparseable response")
            raise BankUnavailableError from exc
