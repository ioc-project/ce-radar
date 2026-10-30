"""Application factory and entrypoint."""

from __future__ import annotations

import asyncio
import logging
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
import uvicorn
from fastapi import FastAPI
from pydantic import ValidationError

from ioc_ce_security_detections.checker import OxpChecker, Sleep
from ioc_ce_security_detections.config import Settings, format_errors
from ioc_ce_security_detections.events import EventValidator, SchemaLoadError
from ioc_ce_security_detections.metrics import Metrics
from ioc_ce_security_detections.routes import register_routes
from ioc_ce_security_detections.sessions import SessionStore
from ioc_ce_security_detections.state import HealthState

logger = logging.getLogger(__name__)


def create_app(
    settings: Settings,
    state: HealthState | None = None,
    *,
    run_checker: bool = True,
    validator: EventValidator | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
    sleep: Sleep = asyncio.sleep,
) -> FastAPI:
    """Build the app. ``run_checker``, ``transport`` and ``sleep`` exist for tests.

    The callback route is registered only when a ``validator`` is given.
    """
    state = state if state is not None else HealthState()
    metrics = Metrics()
    sessions = SessionStore(
        settings.max_ended_sessions,
        settings.max_events_per_session,
        settings.running_session_max_age_seconds,
        index_delay_seconds=settings.event_index_delay_seconds,
        on_drop=metrics.record_drop,
    )
    metrics.bind_sessions(sessions)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if not run_checker:
            yield
            return
        checker = OxpChecker(
            settings, state, sessions=sessions, metrics=metrics, transport=transport, sleep=sleep
        )
        app.state.checker = checker
        checker.start()
        try:
            yield
        finally:
            await checker.stop()

    # Docs and schema endpoints are disabled: only /health, /metrics and the callback are exposed.
    app = FastAPI(
        title="IoC CE Security Detections",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    app.state.sessions = sessions
    register_routes(app, state, metrics, settings=settings, validator=validator, sessions=sessions)
    return app


def log_startup(settings: Settings) -> None:
    logger.info(
        "Starting: listen=%s:%d oxp_api=%s verify_tls=%s interval=%gs timeout=%gs "
        "callback=%s schema=%s max_body=%d max_events_per_session=%d max_ended_sessions=%d "
        "events_page_size=%d running_session_max_age=%gs event_index_delay=%gs",
        settings.host,
        settings.port,
        settings.oxp_api_base_url,
        settings.oxp_verify_tls,
        settings.check_interval_seconds,
        settings.check_timeout_seconds,
        settings.callback_path,
        settings.event_schema_path,
        settings.max_body_bytes,
        settings.max_events_per_session,
        settings.max_ended_sessions,
        settings.events_page_size,
        settings.running_session_max_age_seconds,
        settings.event_index_delay_seconds,
    )
    if settings.check_timeout_seconds > settings.check_interval_seconds:
        logger.warning(
            "Check timeout (%gs) is longer than the collection interval (%gs); "
            "rounds will run back to back after a slow response",
            settings.check_timeout_seconds,
            settings.check_interval_seconds,
        )


def run() -> None:
    try:
        settings = Settings()  # type: ignore[call-arg]
    except ValidationError as exc:
        print("Invalid configuration:", file=sys.stderr)
        for line in format_errors(exc):
            print(f"  {line}", file=sys.stderr)
        raise SystemExit(2) from None
    logging.basicConfig(
        level=settings.log_level.upper(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        validator = EventValidator.load(settings.event_schema_path)
    except SchemaLoadError as exc:
        print("Invalid configuration:", file=sys.stderr)
        print(f"  {exc}", file=sys.stderr)
        raise SystemExit(2) from None
    log_startup(settings)
    uvicorn.run(
        create_app(settings, validator=validator),
        host=settings.host,
        port=settings.port,
        log_level=settings.log_level,
    )
