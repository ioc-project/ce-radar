"""Service configuration, read from OXPMON_* environment variables."""

from __future__ import annotations

from urllib.parse import urlsplit

from pydantic import Field, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_PREFIX = "OXPMON_"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix=ENV_PREFIX, env_file=".env", extra="ignore")

    host: str = Field(default="0.0.0.0", min_length=1)
    port: int = Field(default=8080, ge=1, le=65535)
    check_interval_seconds: float = Field(default=30, gt=0)
    check_timeout_seconds: float = Field(default=10, gt=0)
    oxp_api_base_url: str
    oxp_verify_tls: bool = True

    @field_validator("oxp_api_base_url")
    @classmethod
    def _validate_base_url(cls, value: str) -> str:
        # Messages must never echo the value: it could contain a credential.
        try:
            parts = urlsplit(value)
            parts.port  # noqa: B018 - raises ValueError on an invalid port
        except ValueError:
            raise ValueError("must be a valid http or https URL") from None
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise ValueError("must be an http or https URL with a host")
        if "@" in parts.netloc:
            raise ValueError("must not contain embedded credentials")
        if "?" in value or "#" in value:
            raise ValueError("must not contain a query string or fragment")
        return value.rstrip("/")


def format_errors(exc: ValidationError) -> list[str]:
    """One ``OXPMON_<SETTING>: <message>`` line per error, never including input values."""
    lines = []
    for err in exc.errors(include_url=False, include_input=False, include_context=False):
        name = ENV_PREFIX + str(err["loc"][0]).upper() if err["loc"] else "configuration"
        message = err["msg"].removeprefix("Value error, ")
        lines.append(f"{name}: {message}")
    return lines
