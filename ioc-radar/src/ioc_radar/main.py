#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Application factory and entrypoint."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import sys
from collections.abc import AsyncIterator, Mapping
from contextlib import AsyncExitStack, asynccontextmanager
from typing import Any

import httpx
import uvicorn
from fastapi import FastAPI
from pydantic import ValidationError

from ioc_radar import belief_rogue_detector
from ioc_radar.belief_rogue_detector.contracts.configuration import LLMSettings
from ioc_radar.belief_rogue_detector.detector import Detector
from ioc_radar.checker import ScopeChecker, Sleep
from ioc_radar.config import Settings, format_errors
from ioc_radar.detection.cache import StateCache
from ioc_radar.detection.service import Detect, DetectionService
from ioc_radar.disposition import DispositionService, OutputSignals
from ioc_radar.events import EventValidator, SchemaLoadError
from ioc_radar.grpc_server import GrpcServer
from ioc_radar.mas_id import MasIdCache
from ioc_radar.metrics import Metrics
from ioc_radar.registration import CeIdentity, register_ce, reregister_loop
from ioc_radar.routes import register_routes
from ioc_radar.session_settings import SessionSettingsResolver
from ioc_radar.sessions import SessionStore
from ioc_radar.state import HealthState
from ioc_radar.store_config import (
    SERVER_FIELDS,
    ApplicationConfigRegistrar,
    LoadResult,
    resolve_startup_settings,
    retry_default,
)

logger = logging.getLogger(__name__)


def create_app(
    settings: Settings,
    state: HealthState | None = None,
    *,
    run_checker: bool = True,
    run_grpc: bool = False,
    validator: EventValidator | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
    sleep: Sleep = asyncio.sleep,
    ce_identity: CeIdentity | None = None,
    cfn_transport: httpx.AsyncBaseTransport | None = None,
    cfn_sleep: Sleep = asyncio.sleep,
    detector: Detect | None = None,
    config_retry: bool = False,
) -> FastAPI:
    """Build the app. ``run_checker``, ``run_grpc``, ``transport``, ``sleep``,
    ``cfn_transport``, ``cfn_sleep`` and ``detector`` exist for tests; ``run()`` turns
    ``run_grpc`` on.

    The callback route is registered only when a ``validator`` is given. ``ce_identity`` is what
    CFN returned at registration (None when unregistered); a background retry may replace it.
    ``config_retry`` starts the background retry of the stored configuration (``run()`` sets it
    when the first read at start-up failed).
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
    # Set by the detection service when it has stored a session's output; awaited by Evaluate.
    signals = OutputSignals()
    state_cache = StateCache(settings.state_cache_max_mib * 1024 * 1024)
    metrics.bind_cache(state_cache)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Each part starts only when enabled and stops in reverse order, whatever the others do.
        async with AsyncExitStack() as stack:
            disposition: DispositionService | None = None
            if run_checker:
                # One cache of start-span facts: the session settings and detection both ask it.
                mas_ids = MasIdCache(settings.mas_id_cache_size, settings.check_timeout_seconds)
                checker = ScopeChecker(
                    settings,
                    state,
                    sessions=sessions,
                    metrics=metrics,
                    transport=transport,
                    sleep=sleep,
                    detection=DetectionService(
                        detector if detector is not None else build_detector(settings),
                        settings,
                        metrics,
                        state_cache,
                        app.state.ce_id_provider,
                        mas_ids=mas_ids,
                        app_config=ApplicationConfigRegistrar(settings),
                        signals=signals,
                    ),
                    session_settings=SessionSettingsResolver(
                        settings, app.state.ce_id_provider, mas_ids, metrics
                    ),
                )
                app.state.checker = checker
                disposition = DispositionService(
                    settings,
                    sessions,
                    checker.client,
                    app.state.ce_id_provider,
                    metrics,
                    signals,
                )
                checker.start()
                stack.push_async_callback(checker.stop)
            if run_grpc:
                grpc_server = GrpcServer(settings, metrics, disposition=disposition)
                await grpc_server.start()
                stack.push_async_callback(grpc_server.stop)
            if (
                settings.cfn_url is not None
                and settings.cfn_retry_max_attempts > 0
                and app.state.ce_identity is None
            ):
                retry = asyncio.create_task(
                    reregister_loop(app, settings, transport=cfn_transport, sleep=cfn_sleep),
                    name="cfn-reregister",
                )
                stack.push_async_callback(_cancel, retry)
            if config_retry:
                config_task = asyncio.create_task(
                    retry_default(
                        settings, app.state.ce_id_provider, transport=transport, sleep=sleep
                    ),
                    name="config-retry",
                )
                stack.push_async_callback(_cancel, config_task)
            stack.push_async_callback(_cancel_all, app.state.notification_tasks)
            yield

    # Docs and schema endpoints are disabled: only /health, /metrics and the callback are exposed.
    app = FastAPI(
        title="IoC RADAR",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    app.state.sessions = sessions
    app.state.ce_identity = ce_identity
    app.state.cfn_transport = cfn_transport
    app.state.notification_tasks = set()

    def current_ce_id() -> str | None:
        """The CE id for cognition store output, read at each write."""
        identity: CeIdentity | None = app.state.ce_identity
        if identity is not None:
            return identity.ce_id
        # Registration is off: the configured id is for testing and standalone runs only.
        return str(settings.default_ce_id) if settings.cfn_url is None else None

    app.state.ce_id_provider = current_ce_id
    register_routes(app, state, metrics, settings=settings, validator=validator, sessions=sessions)
    return app


RETIRED_DETECTOR_SETTINGS = (
    "IOCCE_DETECTOR_THRESHOLD",
    "IOCCE_DETECTOR_DECISION_SCORE",
    "IOCCE_DETECTOR_DETECT_FROM_ROUND",
)


# No longer settings: the answer comes from the detector's stored output.
RETIRED_EVALUATE_SETTINGS = ("IOCCE_EVALUATE_DECISION",)


class DetectorPackageError(RuntimeError):
    """The installed detector package does not provide what the CE needs."""


def warn_retired_settings(environ: Mapping[str, str]) -> None:
    """Log the names (never the values) of retired detector settings that are still set."""
    found = [name for name in RETIRED_DETECTOR_SETTINGS if name in environ]
    if found:
        logger.warning(
            "Retired detector settings are ignored (the verdict rules replace them): %s",
            ", ".join(found),
        )
    gone = [name for name in RETIRED_EVALUATE_SETTINGS if name in environ]
    if gone:
        logger.warning(
            "Retired settings are ignored (Evaluate answers from the detector's output): %s",
            ", ".join(gone),
        )


def build_detector(settings: Settings) -> Detector:
    """The one detector of the process. The model endpoint is reached lazily, so an
    unreachable endpoint never fails startup; credentials come from ``OPENAI_*``.

    Raises ``DetectorPackageError`` naming the installed package version when the package
    lacks the verdict rules this CE configures."""
    try:
        from ioc_radar.belief_rogue_detector.contracts.configuration import (
            DetectorConfig,
            MaliciousRule,
            SuspiciousRule,
        )

        config = DetectorConfig(
            model=settings.detector_model,
            suspicious=SuspiciousRule(
                lead=settings.detector_suspicious_lead,
                hold_rounds=settings.detector_suspicious_hold_rounds,
            ),
            malicious=MaliciousRule(
                lead=settings.detector_malicious_lead,
                hold_rounds=settings.detector_malicious_hold_rounds,
            ),
            judge=settings.detector_judge,
            claims=settings.detector_claims,
            forecast_samples=settings.detector_forecast_samples,
        )
    except (ImportError, ValueError) as exc:
        version = getattr(belief_rogue_detector, "__version__", "unknown")
        raise DetectorPackageError(
            f"belief-rogue-detector {version} does not accept the detector settings "
            f"({type(exc).__name__}); rebuild the image"
        ) from None
    llm = LLMSettings(
        max_attempts=settings.detector_max_attempts, timeout_s=settings.detector_timeout_seconds
    )
    # Never the endpoint or the key: those come from OPENAI_* and stay out of the log.
    logger.debug(
        "Detector configured: model=%s suspicious=(lead=%g, hold=%d) malicious=(lead=%g, "
        "hold=%d) judge=%s claims=%s forecast_samples=%d timeout=%gs max_attempts=%d "
        "state_cache_mib=%g",
        settings.detector_model,
        settings.detector_suspicious_lead,
        settings.detector_suspicious_hold_rounds,
        settings.detector_malicious_lead,
        settings.detector_malicious_hold_rounds,
        settings.detector_judge,
        settings.detector_claims,
        settings.detector_forecast_samples,
        settings.detector_timeout_seconds,
        settings.detector_max_attempts,
        settings.state_cache_max_mib,
    )
    return Detector(config, llm=llm)


async def _cancel(task: asyncio.Task[Any]) -> None:
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task


async def _cancel_all(tasks: set[asyncio.Task[None]]) -> None:
    pending = list(tasks)
    for task in pending:
        task.cancel()
    await asyncio.gather(*pending, return_exceptions=True)


def log_startup(settings: Settings) -> None:
    # Set by the image build (APP_VERSION, GIT_COMMIT); "unknown" outside an image.
    logger.info(
        "Build: version=%s commit=%s",
        os.environ.get("APP_VERSION") or "unknown",
        os.environ.get("GIT_COMMIT") or "unknown",
    )
    logger.info(
        "Starting: listen=%s:%d scope_api=%s verify_tls=%s interval=%gs timeout=%gs "
        "callback=%s schema=%s max_body=%d max_events_per_session=%d max_ended_sessions=%d "
        "events_page_size=%d running_session_max_age=%gs event_index_delay=%gs",
        settings.host,
        settings.port,
        settings.scope_api_base_url,
        settings.scope_verify_tls,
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
    logger.info(
        "CFN: url=%s ce=%s version=%s host=%s grpc_port=%d timeout=%gs retry_interval=%gs "
        "retry_max_attempts=%d notifications=%s notification_path=%s",
        settings.cfn_url or "not set",
        settings.ce_name,
        settings.ce_version,
        settings.ce_host,
        settings.grpc_port,
        settings.cfn_timeout_seconds,
        settings.cfn_retry_interval_seconds,
        settings.cfn_retry_max_attempts,
        settings.enable_notifications,
        settings.notification_path,
    )
    if settings.check_timeout_seconds > settings.check_interval_seconds:
        logger.warning(
            "Check timeout (%gs) is longer than the collection interval (%gs); "
            "rounds will run back to back after a slow response",
            settings.check_timeout_seconds,
            settings.check_interval_seconds,
        )


def log_stored_config(settings: Settings, result: LoadResult) -> None:
    """What the stored ``default`` did at start-up. Only the nine numbers and how many agents the
    always-block list holds, never other content (not the agent ids)."""
    if result.status == "unreachable":
        logger.warning(
            "Stored configuration not read (%s); running with the startup values and retrying",
            result.reason,
        )
        return
    logger.info(
        "Stored configuration: status=%s from_store=%s %s always_block_agents=%d",
        result.status,
        ",".join(result.applied) or "none",
        " ".join(
            f"{name}={getattr(settings, name):g}"
            for name in SERVER_FIELDS
            if name != "always_block_agents"
        ),
        len(settings.always_block_agents),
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
    warn_retired_settings(os.environ)
    try:
        detector = build_detector(settings)
    except DetectorPackageError as exc:
        print("Invalid configuration:", file=sys.stderr)
        print(f"  {exc}", file=sys.stderr)
        raise SystemExit(2) from None
    identity: CeIdentity | None = None
    if settings.cfn_url is None:
        logger.info("IOCCE_CFN_URL is not set: running unregistered")
    else:
        # Registered before the app is built: the app needs the ids CFN issues. CFN is expected
        # to retry its health probe until the server below is listening.
        identity = asyncio.run(register_ce(settings))
    # The cognition store holds the tunables that outrank the environment (specs/2026-12-15).
    if identity is not None:
        ce_id: str | None = identity.ce_id
    else:
        ce_id = str(settings.default_ce_id) if settings.cfn_url is None else None
    loaded = asyncio.run(resolve_startup_settings(settings, ce_id))
    settings = loaded.settings
    log_stored_config(settings, loaded)
    uvicorn.run(
        create_app(
            settings,
            validator=validator,
            ce_identity=identity,
            run_grpc=True,
            detector=detector,
            config_retry=loaded.status == "unreachable",
        ),
        host=settings.host,
        port=settings.port,
        log_level=settings.log_level,
    )
