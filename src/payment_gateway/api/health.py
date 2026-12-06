from fastapi import APIRouter, status

from payment_gateway.schemas.health import PingResponse

router = APIRouter(tags=["health"])


@router.get(
    "/",
    response_model=PingResponse,
    status_code=status.HTTP_200_OK,
    summary="Liveness check",
)
async def ping() -> PingResponse:
    return PingResponse(app="payment-gateway-api")
