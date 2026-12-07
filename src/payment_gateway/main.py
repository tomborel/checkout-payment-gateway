"""Application factory, lifespan and exception handlers.

Run with: uvicorn payment_gateway.main:create_app --factory

Error contract (all handlers live here so the HTTP mapping is in one place):
    400  Rejected   {"status": "Rejected", "errors": [{"field", "message"}]}
    404  not found  {"message": ...}  (also a malformed payment id, so the format is not leaked)
    502  bank down  {"message": ...}
    500  unexpected {"message": ...}  (no internals; also a bank 400, which is a gateway bug)

Known trade-off: a request with a bad CVV *and* an expired card reports only the CVV error.
Pydantic validation fails first, and the expiry check needs the clock, so it runs in the service.
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx
from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from payment_gateway.api import health, payments
from payment_gateway.config import Settings
from payment_gateway.domain.errors import (
    BankUnavailableError,
    PaymentNotFoundError,
    PaymentRejectedError,
)
from payment_gateway.repositories.payments import InMemoryPaymentRepository
from payment_gateway.schemas.payments import ErrorDetail, ErrorResponse, MessageResponse

logger = logging.getLogger(__name__)


def _json(status_code: int, body: BaseModel) -> JSONResponse:
    return JSONResponse(status_code=status_code, content=body.model_dump(mode="json"))


def _field_name(error: Any) -> str:
    """Dotted field path without the leading "body"/"path" marker, e.g. "card_number"."""
    if error["type"] == "json_invalid":
        return "body"
    parts = [str(part) for part in error["loc"][1:]]
    return ".".join(parts) or "body"


def _register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        errors = exc.errors()
        if any(error["loc"] and error["loc"][0] == "path" for error in errors):
            # Only the payment id is a path parameter. Its parse error echoes part of the input,
            # so answer with a fixed message.
            return _json(status.HTTP_404_NOT_FOUND, MessageResponse(message="Payment not found"))
        # Pydantic's error dicts carry the offending `input` (card number, CVV): build the body
        # from field and message only, never from the raw errors.
        details = [ErrorDetail(field=_field_name(e), message=e["msg"]) for e in errors]
        return _json(status.HTTP_400_BAD_REQUEST, ErrorResponse(errors=details))

    @app.exception_handler(PaymentRejectedError)
    async def handle_rejected(request: Request, exc: PaymentRejectedError) -> JSONResponse:
        detail = ErrorDetail(field=exc.field, message=exc.message)
        return _json(status.HTTP_400_BAD_REQUEST, ErrorResponse(errors=[detail]))

    @app.exception_handler(BankUnavailableError)
    async def handle_bank_unavailable(request: Request, exc: BankUnavailableError) -> JSONResponse:
        message = "The acquiring bank is unavailable. Please try again later."
        return _json(status.HTTP_502_BAD_GATEWAY, MessageResponse(message=message))

    @app.exception_handler(PaymentNotFoundError)
    async def handle_not_found(request: Request, exc: PaymentNotFoundError) -> JSONResponse:
        return _json(status.HTTP_404_NOT_FOUND, MessageResponse(message="Payment not found"))

    @app.exception_handler(Exception)
    async def handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        # Log the type only: exception messages can contain request data such as card numbers.
        logger.error("Unhandled %s on %s %s", type(exc).__name__, request.method, request.url.path)
        message = MessageResponse(message="Internal server error")
        return _json(status.HTTP_500_INTERNAL_SERVER_ERROR, message)


def _use_accurate_openapi(app: FastAPI) -> None:
    """Drop FastAPI's automatic 422 entry: validation errors are answered with 400 (or 404)."""

    def openapi() -> dict[str, Any]:
        if app.openapi_schema is None:
            schema = get_openapi(
                title=app.title,
                version=app.version,
                openapi_version=app.openapi_version,
                routes=app.routes,
            )
            for path_item in schema["paths"].values():
                for operation in path_item.values():
                    operation["responses"].pop("422", None)
            components = schema.get("components", {}).get("schemas", {})
            components.pop("HTTPValidationError", None)
            components.pop("ValidationError", None)
            app.openapi_schema = schema
        return app.openapi_schema

    app.openapi = openapi  # type: ignore[method-assign]


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved_settings = settings if settings is not None else Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Created once here so every request sees the same payments (POST then GET).
        app.state.payment_repository = InMemoryPaymentRepository()
        # One shared client for the whole process: connection pooling, and a single place to
        # close sockets on shutdown. The bank client supplies the URL and timeout per request.
        async with httpx.AsyncClient() as http_client:
            app.state.http_client = http_client
            logger.info("Shared HTTP client ready (bank=%s)", resolved_settings.bank_base_url)
            yield
        logger.info("Shared HTTP client closed")

    app = FastAPI(title="Payment Gateway", version="0.1.0", lifespan=lifespan)
    app.state.settings = resolved_settings
    app.include_router(health.router)
    app.include_router(payments.router)
    _register_exception_handlers(app)
    _use_accurate_openapi(app)
    return app
