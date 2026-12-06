"""Application settings, read from environment variables prefixed with PAYMENT_GATEWAY_."""

from pydantic import Field, HttpUrl
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PAYMENT_GATEWAY_", frozen=True)

    bank_base_url: HttpUrl = HttpUrl("http://localhost:8080")
    bank_timeout_seconds: float = Field(default=5.0, gt=0)
