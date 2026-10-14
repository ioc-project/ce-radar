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

from oxp_health_monitor.checker import OxpChecker, Sleep
from oxp_health_monitor.config import Settings, format_errors
from oxp_health_monitor.metrics import Metrics
from oxp_health_monitor.routes import register_routes
from oxp_health_monitor.state import HealthState

logger = logging.getLogger(__name__)


def create_app(
    settings: Settings,
    state: HealthState | None = None,
    *,
    run_checker: bool = True,
    transport: httpx.AsyncBaseTransport | None = None,
    sleep: Sleep = asyncio.sleep,
) -> FastAPI:
    """Build the app. ``run_checker``, ``transport`` and ``sleep`` exist for tests."""
    state = state if state is not None else HealthState()
    metrics = Metrics()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if not run_checker:
            yield
            return
        checker = OxpChecker(settings, state, metrics=metrics, transport=transport, sleep=sleep)
        app.state.checker = checker
        checker.start()
        try:
            yield
        finally:
            await checker.stop()

    # Docs and schema endpoints are disabled: only /health and /metrics may be exposed.
    app = FastAPI(
        title="OXP Health Monitor",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    register_routes(app, state, metrics)
    return app


def log_startup(settings: Settings) -> None:
    logger.info(
        "Starting: listen=%s:%d oxp_api=%s verify_tls=%s interval=%gs timeout=%gs",
        settings.host,
        settings.port,
        settings.oxp_api_base_url,
        settings.oxp_verify_tls,
        settings.check_interval_seconds,
        settings.check_timeout_seconds,
    )
    if settings.check_timeout_seconds > settings.check_interval_seconds:
        logger.warning(
            "Check timeout (%gs) is longer than the check interval (%gs); "
            "checks will run back to back after a slow response",
            settings.check_timeout_seconds,
            settings.check_interval_seconds,
        )


def run() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    try:
        settings = Settings()  # type: ignore[call-arg]
    except ValidationError as exc:
        print("Invalid configuration:", file=sys.stderr)
        for line in format_errors(exc):
            print(f"  {line}", file=sys.stderr)
        raise SystemExit(2) from None
    log_startup(settings)
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port)
