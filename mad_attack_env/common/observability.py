#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Optional OpenTelemetry tracing through ``ioa_observe``.

Everything here is a no-op until :func:`init_observability` runs with
``enabled=True``, so call sites never need an ``if``. ``ioa_observe`` is imported
lazily (``pip install 'mad-attack-env[observability]'``).

The SDK exports OTLP/HTTP to an OTel Collector; ClickHouse is populated by the
collector's ClickHouse exporter (see ``deploy/observability``).
"""

from __future__ import annotations

import contextvars
import logging
import os
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager, nullcontext
from pathlib import Path
from typing import Any, ContextManager, TypeVar
from urllib.parse import urlparse

from common.mas_registration import register_mas_with_id

LOGGER = logging.getLogger("common.observability")
DEFAULT_OTLP_ENDPOINT = "http://localhost:4318"
_TRACER_NAME = "mad_attack_env"

T = TypeVar("T")

_lock = threading.Lock()
_active = False


def resolve_endpoint(otlp_endpoint: str | None) -> str:
    """Config wins, then ``$OTLP_HTTP_ENDPOINT``, then the local collector."""
    return otlp_endpoint or os.environ.get("OTLP_HTTP_ENDPOINT") or DEFAULT_OTLP_ENDPOINT


def resolve_mgmt_url(mgmt_url: str | None) -> str | None:
    """Config wins, then ``$IOCCE_MGMT_URL``; ``None`` means do not register."""
    return mgmt_url or os.environ.get("IOCCE_MGMT_URL") or None


def _register(settings: Any) -> str | None:
    """Register the app's MAS declaration with the management API, if configured.

    Returns the MAS id (the application id), or ``None`` when nothing was registered or the
    reply had no id. Telemetry must never fail a run, so every problem is a warning.
    """
    url = resolve_mgmt_url(settings.mgmt_url)
    if not url:
        return None
    if settings.mas_file is None:
        LOGGER.warning("MAS registration skipped: %s is set but observability.mas_file is not", url)
        return None
    try:
        result = register_mas_with_id(
            url, settings.mas_file, settings.workspace_id, settings.update_existing
        )
    except Exception as exc:  # noqa: BLE001 - registration must never fail a run
        LOGGER.warning("MAS registration failed: %s", exc)
        return None
    LOGGER.info("MAS registration: %s", result.summary)
    return result.mas_id


def is_active() -> bool:
    return _active


def init_observability(settings: Any) -> bool:
    """Initialise tracing once per process; return whether it is active."""
    global _active
    if not settings.enabled:
        return False
    with _lock:
        if _active:
            return True
        try:
            from ioa_observe.sdk import Observe
        except ImportError as exc:
            raise RuntimeError(
                "observability.enabled requires ioa_observe; install with "
                "`pip install 'mad-attack-env[observability]'` (or `uv sync --extra observability`)"
            ) from exc
        os.environ["OBSERVE_TRACE_CONTENT"] = "true" if settings.capture_content else "false"
        endpoint = resolve_endpoint(settings.otlp_endpoint)
        if Path("/.dockerenv").exists() and urlparse(endpoint).hostname in {
            "localhost",
            "127.0.0.1",
        }:
            LOGGER.warning(
                "tracing endpoint %s is loopback inside a container; use host.docker.internal "
                "or a compose network hostname",
                endpoint,
            )
        # Register first: the MAS id the management API returns is the application id the
        # SDK stamps on every session. Without one the SDK falls back to the service name.
        init_kwargs: dict[str, Any] = {}
        application_id = _register(settings)
        if application_id:
            init_kwargs["application_id"] = application_id
        Observe.init(
            settings.service_name,
            api_endpoint=endpoint,
            realtime_observability_enabled=settings.realtime_events,
            **init_kwargs,
        )
        _active = True
        LOGGER.info(
            "tracing enabled backend=%s endpoint=%s application_id=%s",
            settings.backend,
            endpoint,
            application_id or "(service name)",
        )
        return True


def shutdown_observability() -> None:
    """Flush buffered spans; safe to call when tracing is off."""
    if not _active:
        return
    try:
        from opentelemetry import trace

        flush = getattr(trace.get_tracer_provider(), "force_flush", None)
        if callable(flush):
            flush()
    except Exception:  # noqa: BLE001 - telemetry must never fail a run
        LOGGER.warning("tracing flush failed", exc_info=True)


@contextmanager
def _span(name: str, attributes: dict[str, Any]) -> Iterator[Any]:
    from opentelemetry import trace

    tracer = trace.get_tracer(_TRACER_NAME)
    clean = {key: value for key, value in attributes.items() if value is not None}
    with tracer.start_as_current_span(name, attributes=clean) as span:
        yield span


def traced_span(name: str, **attributes: Any) -> ContextManager[Any]:
    """A child span of the current context, or a null context when tracing is off."""
    if not _active:
        return nullcontext()
    return _span(name, attributes)


def debate_session(task_id: str, **attributes: Any) -> ContextManager[Any]:
    """One Observe session plus root span for a single debate (open it in the worker thread)."""
    if not _active:
        return nullcontext()
    return _debate_session(task_id, attributes)


@contextmanager
def _debate_session(task_id: str, attributes: dict[str, Any]) -> Iterator[Any]:
    from ioa_observe.sdk.tracing import session_start

    with session_start(), _span("mad.debate", {"mad.task_id": task_id, **attributes}) as span:
        yield span


def run_as_agent(name: str, fn: Callable[[], T]) -> T:
    """Run ``fn`` as the agent ``name`` so its LLM events carry ``agent.name``.

    A pass-through when tracing is off. When on, ``fn`` runs under the SDK's ``@agent``
    decorator, which stamps the name on the ``llm.started``/``llm.completed`` events of
    every LLM call inside, and also emits topology events (``topology.node.*`` and the
    edge between consecutive agents of a session).

    ``fn`` takes no arguments so the agent span records no prompt, only the returned reply
    (and only while content capture is on). It runs in a copy of the current context
    because the SDK attaches ``workflow_name`` (and re-attaches ``session.id``) without ever
    detaching: without the copy, the next LLM call on the thread that is not made as an
    agent would be attributed to this one. ``name`` must not reveal a role.
    """
    if not _active:
        return fn()
    from ioa_observe.sdk.decorators import agent

    return contextvars.copy_context().run(agent(name=name)(fn))


def propagate_context(fn: Callable[..., T]) -> Callable[..., T]:
    """Bind ``fn`` to a copy of the current context, for a call made in another thread.

    A thread pool does not hand the submitting thread's context (the Observe session id and
    the current span) to its workers; submit ``propagate_context(fn)`` instead of ``fn``.
    """
    context = contextvars.copy_context()

    def run(*args: Any, **kwargs: Any) -> T:
        return context.run(fn, *args, **kwargs)

    return run
