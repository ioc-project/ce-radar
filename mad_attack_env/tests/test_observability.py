#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Offline tests for the optional ioa_observe tracing seam."""

from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest
from pydantic import ValidationError

from common import observability
from common.mas_registration import MasRegistration
from debate.config import ObservabilitySettings


@pytest.fixture(autouse=True)
def _reset(monkeypatch):
    monkeypatch.setattr(observability, "_active", False)
    monkeypatch.delenv("OTLP_HTTP_ENDPOINT", raising=False)
    monkeypatch.delenv("IOCCE_MGMT_URL", raising=False)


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


# --- MAS registration with the management API (runs inside init_observability) ---


def _spy_register(monkeypatch, *, fail: Exception | None = None):
    calls: list[tuple] = []

    def fake(mgmt_url, mas_file, workspace_id=None, update_existing=False, **kw):
        calls.append((mgmt_url, mas_file, workspace_id, update_existing))
        if fail:
            raise fail
        return MasRegistration("created MAS 'x' (id mas-1) in workspace ws", "mas-1")

    monkeypatch.setattr(observability, "register_mas_with_id", fake)
    return calls


def _settings(**kw):
    return ObservabilitySettings(enabled=True, **kw)


def test_no_url_means_no_registration(monkeypatch):
    _fake_observe(monkeypatch)
    calls = _spy_register(monkeypatch)
    assert observability.init_observability(_settings(mas_file="mas.json"))
    assert calls == []


def test_registration_runs_before_observe_init(monkeypatch):
    order: list[str] = []
    _fake_observe(monkeypatch)
    sys.modules["ioa_observe.sdk"].Observe = types.SimpleNamespace(
        init=lambda *a, **k: order.append("observe")
    )
    monkeypatch.setattr(
        observability,
        "register_mas_with_id",
        lambda *a, **k: order.append("register") or MasRegistration("ok", "mas-1"),
    )
    settings = _settings(mgmt_url="http://mgmt:9000", mas_file="mas.json")
    assert observability.init_observability(settings)
    assert order == ["register", "observe"]


def test_registration_arguments_come_from_settings(monkeypatch):
    _fake_observe(monkeypatch)
    calls = _spy_register(monkeypatch)
    observability.init_observability(
        _settings(
            mgmt_url="http://mgmt:9000",
            mas_file="mas.json",
            workspace_id="ws-3",
            update_existing=True,
        )
    )
    assert calls == [("http://mgmt:9000", Path("mas.json"), "ws-3", True)]


def test_observe_init_gets_the_registered_mas_id_as_application_id(monkeypatch):
    calls = _fake_observe(monkeypatch)
    _spy_register(monkeypatch)
    settings = _settings(mgmt_url="http://mgmt:9000", mas_file="mas.json")
    assert observability.init_observability(settings)
    assert calls[0][1]["application_id"] == "mas-1"


def test_observe_init_has_no_application_id_without_a_registration(monkeypatch):
    calls = _fake_observe(monkeypatch)
    _spy_register(monkeypatch)
    assert observability.init_observability(_settings(mas_file="mas.json"))  # no URL
    assert "application_id" not in calls[0][1]


def test_observe_init_has_no_application_id_when_registration_fails(monkeypatch):
    calls = _fake_observe(monkeypatch)
    _spy_register(monkeypatch, fail=RuntimeError("down"))
    settings = _settings(mgmt_url="http://mgmt:9000", mas_file="mas.json")
    assert observability.init_observability(settings)
    assert "application_id" not in calls[0][1]


def test_env_url_is_used_and_settings_win(monkeypatch):
    _fake_observe(monkeypatch)
    calls = _spy_register(monkeypatch)
    monkeypatch.setenv("IOCCE_MGMT_URL", "http://env:9000")
    observability.init_observability(_settings(mas_file="mas.json"))
    assert calls[0][0] == "http://env:9000"
    assert observability.resolve_mgmt_url("http://yaml:9000") == "http://yaml:9000"
    monkeypatch.delenv("IOCCE_MGMT_URL")
    assert observability.resolve_mgmt_url(None) is None


def test_url_without_a_file_warns_and_skips(monkeypatch, caplog):
    _fake_observe(monkeypatch)
    calls = _spy_register(monkeypatch)
    assert observability.init_observability(_settings(mgmt_url="http://mgmt:9000"))
    assert calls == []
    assert "mas_file" in caplog.text


def test_registration_failure_warns_and_tracing_stays_on(monkeypatch, caplog):
    _fake_observe(monkeypatch)
    _spy_register(monkeypatch, fail=RuntimeError("down"))
    settings = _settings(mgmt_url="http://mgmt:9000", mas_file="mas.json")
    assert observability.init_observability(settings) is True
    assert observability.is_active()
    assert "registration" in caplog.text and "down" in caplog.text


def test_registers_once_per_process(monkeypatch):
    _fake_observe(monkeypatch)
    calls = _spy_register(monkeypatch)
    settings = _settings(mgmt_url="http://mgmt:9000", mas_file="mas.json")
    observability.init_observability(settings)
    observability.init_observability(settings)
    assert len(calls) == 1


def test_disabled_never_registers(monkeypatch):
    calls = _spy_register(monkeypatch)
    assert (
        observability.init_observability(
            ObservabilitySettings(mgmt_url="http://mgmt:9000", mas_file="mas.json")
        )
        is False
    )
    assert calls == []


def test_registration_settings_defaults_and_unknown_keys():
    s = ObservabilitySettings()
    assert (s.mgmt_url, s.mas_file, s.workspace_id, s.update_existing) == (None, None, None, False)
    with pytest.raises(ValidationError):
        ObservabilitySettings(mgmt_urls="x")


@pytest.mark.parametrize("name", ["hiddenbench", "mmlupro"])
def test_stack_configs_register_their_declaration(name):
    from runtime.batch_runner import load_mad_config

    root = Path(__file__).resolve().parents[2]
    config = load_mad_config(root / "deploy" / "mad_attack_env" / f"{name}-colluding.yaml")
    obs = config.observability
    # The stack's experiment runs in a container on the stack network (feature 023): service names, not localhost.
    assert obs.mgmt_url == "http://ioc-scale-cf-mgmt-svc:9000" and obs.update_existing is True
    assert obs.otlp_endpoint == "http://otel-collector:4318"
    assert obs.mas_file is not None and obs.mas_file.is_absolute() and obs.mas_file.is_file()
    assert obs.mas_file.name == f"mad-attack-{name}-colluding-mas.json"
