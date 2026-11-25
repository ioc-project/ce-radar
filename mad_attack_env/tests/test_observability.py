#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Offline tests for the optional ioa_observe tracing seam."""

from __future__ import annotations

import sys
import types

import pytest
from pydantic import ValidationError

from common import observability
from debate.config import ObservabilitySettings


@pytest.fixture(autouse=True)
def _reset(monkeypatch):
    monkeypatch.setattr(observability, "_active", False)
    monkeypatch.delenv("OTLP_HTTP_ENDPOINT", raising=False)


def _fake_observe(monkeypatch):
    calls: list[tuple] = []
    sdk = types.ModuleType("ioa_observe.sdk")
    sdk.Observe = types.SimpleNamespace(init=lambda *a, **k: calls.append((a, k)))
    monkeypatch.setitem(sys.modules, "ioa_observe", types.ModuleType("ioa_observe"))
    monkeypatch.setitem(sys.modules, "ioa_observe.sdk", sdk)
    return calls


def test_disabled_is_a_noop():
    assert observability.init_observability(ObservabilitySettings()) is False
    with observability.traced_span("x"), observability.debate_session("t"):
        pass
    observability.shutdown_observability()


def test_enabled_inits_once_with_endpoint_precedence(monkeypatch):
    calls = _fake_observe(monkeypatch)
    monkeypatch.setenv("OTLP_HTTP_ENDPOINT", "http://env:4318")
    settings = ObservabilitySettings(enabled=True, capture_content=True)
    assert observability.init_observability(settings)
    assert observability.init_observability(settings)
    assert len(calls) == 1
    assert calls[0][1]["api_endpoint"] == "http://env:4318"
    assert calls[0][1]["realtime_observability_enabled"] is True
    assert observability.os.environ["OBSERVE_TRACE_CONTENT"] == "true"


def test_yaml_endpoint_beats_env(monkeypatch):
    monkeypatch.setenv("OTLP_HTTP_ENDPOINT", "http://env:4318")
    assert observability.resolve_endpoint("http://yaml:4318") == "http://yaml:4318"
    monkeypatch.delenv("OTLP_HTTP_ENDPOINT")
    assert observability.resolve_endpoint(None) == observability.DEFAULT_OTLP_ENDPOINT


def test_missing_package_raises_clear_error(monkeypatch):
    monkeypatch.setitem(sys.modules, "ioa_observe", None)
    monkeypatch.setitem(sys.modules, "ioa_observe.sdk", None)
    with pytest.raises(RuntimeError, match="observability"):
        observability.init_observability(ObservabilitySettings(enabled=True))


def test_unknown_keys_rejected():
    with pytest.raises(ValidationError):
        ObservabilitySettings(bogus=1)


def test_chat_span_attributes(monkeypatch):
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(observability, "_active", True)
    monkeypatch.setattr(
        "opentelemetry.trace.get_tracer",
        lambda name, *a, **k: provider.get_tracer(name),
    )
    with observability.traced_span("mad.llm.chat", **{"mad.model": "m", "skip": None}) as span:
        span.set_attribute("mad.call_id", "abc")
    (finished,) = exporter.get_finished_spans()
    assert finished.attributes == {"mad.model": "m", "mad.call_id": "abc"}


# ------------------------------------------------------------- agent naming


def _fake_agent_decorator(monkeypatch):
    """A stand-in for ``ioa_observe.sdk.decorators.agent`` that leaks context like the SDK."""
    from opentelemetry.context import attach, set_value

    applied: list[str] = []
    decorators = types.ModuleType("ioa_observe.sdk.decorators")

    def agent(name=None, **_):
        def decorate(fn):
            def wrapped(*args, **kwargs):
                applied.append(name)
                attach(set_value("workflow_name", name))  # never detached, as in the SDK
                return fn(*args, **kwargs)

            return wrapped

        return decorate

    decorators.agent = agent
    monkeypatch.setitem(sys.modules, "ioa_observe", types.ModuleType("ioa_observe"))
    monkeypatch.setitem(sys.modules, "ioa_observe.sdk", types.ModuleType("ioa_observe.sdk"))
    monkeypatch.setitem(sys.modules, "ioa_observe.sdk.decorators", decorators)
    return applied


def test_run_as_agent_is_a_pass_through_when_tracing_is_off(monkeypatch):
    monkeypatch.setitem(sys.modules, "ioa_observe", None)  # importing it would fail
    monkeypatch.setitem(sys.modules, "ioa_observe.sdk.decorators", None)
    assert observability.run_as_agent("Agent 1", lambda: "reply") == "reply"


def test_run_as_agent_applies_the_agent_decorator_with_the_seat_name(monkeypatch):
    applied = _fake_agent_decorator(monkeypatch)
    monkeypatch.setattr(observability, "_active", True)
    assert observability.run_as_agent("Agent 3", lambda: "reply") == "reply"
    assert applied == ["Agent 3"]


def test_run_as_agent_does_not_leak_the_sdk_context(monkeypatch):
    from opentelemetry.context import get_value

    _fake_agent_decorator(monkeypatch)
    monkeypatch.setattr(observability, "_active", True)
    seen_inside = []
    observability.run_as_agent("Agent 2", lambda: seen_inside.append(get_value("workflow_name")))
    assert seen_inside == ["Agent 2"]
    assert get_value("workflow_name") is None  # a later non-agent call is not attributed


def test_run_as_agent_lets_errors_through(monkeypatch):
    _fake_agent_decorator(monkeypatch)
    monkeypatch.setattr(observability, "_active", True)

    def boom():
        raise ValueError("bad reply")

    with pytest.raises(ValueError, match="bad reply"):
        observability.run_as_agent("Agent 1", boom)


def test_propagate_context_hands_the_submitting_threads_context_to_a_worker():
    from concurrent.futures import ThreadPoolExecutor

    from opentelemetry.context import attach, detach, get_value, set_value

    token = attach(set_value("session.id", "s-1"))
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            plain = pool.submit(lambda: get_value("session.id")).result()
            carried = pool.submit(
                observability.propagate_context(lambda: get_value("session.id"))
            ).result()
    finally:
        detach(token)
    assert plain is None
    assert carried == "s-1"
