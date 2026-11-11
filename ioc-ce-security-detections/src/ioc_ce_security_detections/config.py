"""Service configuration, read from IOCCE_* environment variables."""

from __future__ import annotations

from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import Field, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_PREFIX = "IOCCE_"
RESERVED_PATHS = ("/health", "/metrics")
DEFAULT_SCHEMA_PATH = (
    "../ioc-scaling-oxp/event-exporter/internal/otlp/realtime-client-event.schema.json"
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix=ENV_PREFIX, env_file=".env", extra="ignore")

    host: str = Field(default="0.0.0.0", min_length=1)
    port: int = Field(default=8080, ge=1, le=65535)
    check_interval_seconds: float = Field(default=30, gt=0)
    check_timeout_seconds: float = Field(default=10, gt=0)
    oxp_api_base_url: str
    oxp_verify_tls: bool = True
    # Identifies this CE in the OXP cognition store.
    ce_id: UUID = UUID("bbb8abd7-982b-4d07-908d-bc0204930d30")
    event_schema_path: str = Field(default=DEFAULT_SCHEMA_PATH, min_length=1)
    callback_path: str = "/callback"
    max_body_bytes: int = Field(default=1_048_576, gt=0)
    max_events_per_session: int = Field(default=10_000, gt=0)
    max_ended_sessions: int = Field(default=1_000, gt=0)
    # 1000 is the largest page the OXP events endpoint accepts. The bound is inclusive, so a
    # resumed request returns the last stored event again: a page of 1 could never advance.
    events_page_size: int = Field(default=500, ge=2, le=1000)
    running_session_max_age_seconds: float = Field(default=86_400, gt=0)
    # Longest time OXP is assumed to need to index an event after it happens. The last request
    # for a completed session is sent only this long after the completion was received.
    event_index_delay_seconds: float = Field(default=5, ge=0)
    log_level: Literal["debug", "info", "warning", "error", "critical"] = "info"

    @field_validator("log_level", mode="before")
    @classmethod
    def _normalise_log_level(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("callback_path")
    @classmethod
    def _validate_callback_path(cls, value: str) -> str:
        if not value.startswith("/") or value.rstrip("/") in RESERVED_PATHS:
            raise ValueError("must start with '/' and must not use a path reserved by the service")
        return value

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
    """One ``IOCCE_<SETTING>: <message>`` line per error, never including input values."""
    lines = []
    for err in exc.errors(include_url=False, include_input=False, include_context=False):
        name = ENV_PREFIX + str(err["loc"][0]).upper() if err["loc"] else "configuration"
        message = err["msg"].removeprefix("Value error, ")
        lines.append(f"{name}: {message}")
    return lines
