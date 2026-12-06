import uuid
from typing import Any

from fastapi import APIRouter, status

from payment_gateway.dependencies import PaymentServiceDep
from payment_gateway.schemas.payments import (
    ErrorResponse,
    MessageResponse,
    PaymentResponse,
    PostPaymentRequest,
)

router = APIRouter(prefix="/payments", tags=["payments"])

_INTERNAL_ERROR: dict[int | str, dict[str, Any]] = {
    500: {"model": MessageResponse, "description": "Unexpected gateway error"},
}


@router.post(
    "",
    response_model=PaymentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Process a payment",
    description="Returns 201 for both Authorized and Declined: a payment was created either way.",
    responses={
        400: {
            "model": ErrorResponse,
            "description": "Rejected: the request is invalid or the card has expired. Nothing "
            "was sent to the bank or stored.",
        },
        502: {
            "model": MessageResponse,
            "description": "The acquiring bank could not be reached. Nothing was stored.",
        },
        **_INTERNAL_ERROR,
    },
)
async def create_payment(
    payment_request: PostPaymentRequest, service: PaymentServiceDep
) -> PaymentResponse:
    return PaymentResponse.from_payment(await service.process(payment_request))


@router.get(
    "/{payment_id}",
    response_model=PaymentResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve a payment",
    responses={
        404: {
            "model": MessageResponse,
            "description": "No such payment. A malformed id is also 404, so the id format "
            "is not leaked.",
        },
        **_INTERNAL_ERROR,
    },
)
# async although nothing is awaited: it keeps every repository access on the event loop, which
# is what makes the lock-free in-memory repository safe. A plain `def` would run in a thread.
async def get_payment(payment_id: uuid.UUID, service: PaymentServiceDep) -> PaymentResponse:
    return PaymentResponse.from_payment(service.get(payment_id))
