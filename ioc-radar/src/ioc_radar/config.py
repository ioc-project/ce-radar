#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Service configuration, read from IOCCE_* environment variables."""

from __future__ import annotations

from importlib import metadata
from typing import Annotated, Final, Literal, Self
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import Field, ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_PREFIX = "IOCCE_"
RESERVED_PATHS = ("/health", "/metrics")
# CFN sends enforcement checks only to a CASA CE; the type is announced at registration and
# returned by GetInfo, never configured.
CE_TYPE: Final = "CASA"
DEFAULT_CE_NAME = "ioc-radar"
DEFAULT_SCHEMA_PATH = "schema/realtime-client-event.schema.json"


# Constraints of the tunables that can also be stored in the cognition store
# (``ioc_radar.store_config``): one definition, used by ``Settings`` and by the stored values.
CheckIntervalSeconds = Annotated[float, Field(gt=0)]
CheckTimeoutSeconds = Annotated[float, Field(gt=0)]
MaxEventsPerSession = Annotated[int, Field(gt=0)]
MaxEndedSessions = Annotated[int, Field(gt=0)]
# 1000 is the largest page the SCOPE events endpoint accepts. The bound is inclusive, so a
# resumed request returns the last stored event again: a page of 1 could never advance.
EventsPageSize = Annotated[int, Field(ge=2, le=1000)]
EventIndexDelaySeconds = Annotated[float, Field(ge=0)]
RunningSessionMaxAgeSeconds = Annotated[float, Field(gt=0)]
MasIdCacheSize = Annotated[int, Field(ge=1)]
StateCacheMaxMib = Annotated[float, Field(gt=0)]


def _package_version() -> str:
    try:
        return metadata.version(DEFAULT_CE_NAME)
    except metadata.PackageNotFoundError:
        return "0.0.0"


def _check_http_url(value: str) -> str:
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


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix=ENV_PREFIX, env_file=".env", extra="ignore")

    host: str = Field(default="0.0.0.0", min_length=1)
    port: int = Field(default=8080, ge=1, le=65535)
    check_interval_seconds: CheckIntervalSeconds = 30
    check_timeout_seconds: CheckTimeoutSeconds = 10
    scope_api_base_url: str
    scope_verify_tls: bool = True
    event_schema_path: str = Field(default=DEFAULT_SCHEMA_PATH, min_length=1)
    callback_path: str = "/callback"
    max_body_bytes: int = Field(default=1_048_576, gt=0)
    max_events_per_session: MaxEventsPerSession = 10_000
    max_ended_sessions: MaxEndedSessions = 1_000
    events_page_size: EventsPageSize = 500
    running_session_max_age_seconds: RunningSessionMaxAgeSeconds = 86_400
    # Longest time SCOPE is assumed to need to index an event after it happens. The last request
    # for a completed session is sent only this long after the completion was received.
    event_index_delay_seconds: EventIndexDelaySeconds = 5
    log_level: Literal["debug", "info", "warning", "error", "critical"] = "info"
    # Cognition Fabric (CFN) integration. Without cfn_url the CE runs unregistered.
    cfn_url: str | None = None
    # Total deadline of one registration attempt (POST plus any PATCH).
    cfn_timeout_seconds: float = Field(default=10, gt=0)
    cfn_retry_interval_seconds: float = Field(default=30, gt=0)
    # Background attempts after a failed first registration; 0 disables retry.
    cfn_retry_max_attempts: int = Field(default=10, ge=0)
    grpc_port: int = Field(default=50051, ge=1, le=65535)
    # Host the fabric uses to reach this CE (enforcement, health and notifications).
    ce_host: str = Field(default="localhost", min_length=1)
    ce_name: str = Field(default=DEFAULT_CE_NAME, min_length=1)
    ce_version: str = Field(default_factory=_package_version, min_length=1)
    evaluate_decision: Literal["allow", "deny"] = "allow"
    enable_notifications: bool = True
    notification_path: str = "/notification"
    # Memory the cached session states may use, as the size of their stored (JSON) form.
    state_cache_max_mib: StateCacheMaxMib = 256
    # Sessions whose MAS id (read from the session.start span) is remembered, least recently
    # used first out; a session found here is not looked up again.
    mas_id_cache_size: MasIdCacheSize = 1024
    # Superseded detection results kept per session in the ``history`` store item (newest last);
    # the oldest are dropped first. 0 turns the history off (nothing is read or written).
    output_history_length: int = Field(default=10, ge=0)
    # Rogue-participant detector. The model is required; credentials come from OPENAI_API_KEY
    # and OPENAI_BASE_URL in the environment, never from IOCCE_* settings.
    detector_model: str = Field(min_length=1)
    # Verdict rules: an agent whose manipulator chance leads by `lead` for `hold_rounds` scored
    # rounds in a row is suspicious (benign again once it no longer leads) or malicious (final).
    detector_suspicious_lead: float = Field(default=1.25, gt=1, allow_inf_nan=False)
    detector_suspicious_hold_rounds: int = Field(default=2, ge=1)
    detector_malicious_lead: float = Field(default=4.0, gt=1, allow_inf_nan=False)
    detector_malicious_hold_rounds: int = Field(default=2, ge=1)
    detector_judge: bool = True
    detector_claims: bool = True
    detector_forecast_samples: int = Field(default=1, ge=1, le=3)
    detector_timeout_seconds: float = Field(default=600, gt=0)
    detector_max_attempts: int = Field(default=8, ge=1)
    # Longest wait for a detector run in flight when the service stops.
    detector_shutdown_seconds: float = Field(default=10, ge=0)
    # Cognition store id for testing and standalone runs; used only when cfn_url is not set.
    default_ce_id: UUID = UUID("bbb8abd7-982b-4d07-908d-bc0204930d30")

    @field_validator("log_level", mode="before")
    @classmethod
    def _normalise_log_level(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("evaluate_decision", mode="before")
    @classmethod
    def _normalise_decision(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("callback_path", "notification_path")
    @classmethod
    def _validate_path(cls, value: str) -> str:
        if not value.startswith("/") or value.rstrip("/") in RESERVED_PATHS:
            raise ValueError("must start with '/' and must not use a path reserved by the service")
        return value

    @model_validator(mode="after")
    def _validate_collisions(self) -> Self:
        if self.grpc_port == self.port:
            raise ValueError("IOCCE_GRPC_PORT must differ from IOCCE_PORT")
        if self.notification_path.rstrip("/") == self.callback_path.rstrip("/"):
            raise ValueError("IOCCE_NOTIFICATION_PATH must differ from IOCCE_CALLBACK_PATH")
        if self.detector_malicious_lead < self.detector_suspicious_lead:
            raise ValueError(
                "IOCCE_DETECTOR_MALICIOUS_LEAD must be at least IOCCE_DETECTOR_SUSPICIOUS_LEAD"
            )
        return self

    @field_validator("scope_api_base_url")
    @classmethod
    def _validate_base_url(cls, value: str) -> str:
        return _check_http_url(value)

    @field_validator("cfn_url", mode="before")
    @classmethod
    def _empty_is_unset(cls, value: object) -> object:
        # docker compose passes an unset variable as an empty string.
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator("cfn_url")
    @classmethod
    def _validate_cfn_url(cls, value: str | None) -> str | None:
        return None if value is None else _check_http_url(value)


def format_errors(exc: ValidationError) -> list[str]:
    """One ``IOCCE_<SETTING>: <message>`` line per error, never including input values."""
    lines = []
    for err in exc.errors(include_url=False, include_input=False, include_context=False):
        name = ENV_PREFIX + str(err["loc"][0]).upper() if err["loc"] else "configuration"
        message = err["msg"].removeprefix("Value error, ")
        lines.append(f"{name}: {message}")
    return lines
