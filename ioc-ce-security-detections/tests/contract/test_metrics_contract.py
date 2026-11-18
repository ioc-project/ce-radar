#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import httpx
import pytest
from fastapi.testclient import TestClient
from prometheus_client.parser import text_string_to_metric_families

from ioc_ce_security_detections.main import create_app


def names(text: str) -> set[str]:
    return {f.name for f in text_string_to_metric_families(text)}


def test_metrics_is_scrapeable_text_before_any_check(settings, state):
    with TestClient(create_app(settings, state, run_checker=False)) as c:
        r = c.get("/metrics")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/plain")
    assert {"oxp_checks", "oxp_check_duration_seconds"} <= names(r.text)


def test_metrics_exposes_required_series_after_requests(settings, state):
    import time

    from ioc_ce_security_detections.state import HealthState  # noqa: F401

    async def fast_sleep(_):
        import asyncio

        await asyncio.sleep(0.01)

    app = create_app(
        settings,
        state,
        transport=httpx.MockTransport(lambda r: httpx.Response(404)),
        sleep=fast_sleep,
    )
    app.state.sessions.apply_event("topology.session.started", "s-1")
    with TestClient(app) as c:
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline and "oxp_up" not in c.get("/metrics").text:
            time.sleep(0.01)
        text = c.get("/metrics").text
    assert {
        "oxp_checks",
        "oxp_check_duration_seconds",
        "oxp_up",
        "oxp_last_success_timestamp_seconds",
    } <= names(text)


def test_metrics_makes_no_outbound_call(settings, state, monkeypatch):
    async def boom(*a, **k):
        raise AssertionError("outbound call from /metrics")

    monkeypatch.setattr(httpx.AsyncClient, "send", boom)
    with TestClient(create_app(settings, state, run_checker=False)) as c:
        assert c.get("/metrics").status_code == 200


@pytest.mark.parametrize("path", ["/metrics"])
def test_only_get_allowed(settings, state, path):
    with TestClient(create_app(settings, state, run_checker=False)) as c:
        assert c.post(path).status_code == 405


def test_session_and_collection_series_exist_before_any_activity(settings, state):
    with TestClient(create_app(settings, state, run_checker=False)) as c:
        text = c.get("/metrics").text
    assert {
        "sessions_running",
        "sessions_ended",
        "collection_rounds",
        "collected_events",
        "collection_events_skipped",
        "store_dropped",
    } <= names(text)
    assert "sessions_running 0.0" in text and "sessions_ended 0.0" in text
    for outcome in ("ok", "partial", "failed", "idle"):
        assert f'collection_rounds_total{{outcome="{outcome}"}} 0.0' in text
    for kind in ("events", "sessions", "stale"):
        assert f'store_dropped_total{{kind="{kind}"}} 0.0' in text
    assert "collected_events_total 0.0" in text and "collection_events_skipped_total 0.0" in text


def test_existing_series_are_still_exposed(settings, state):
    with TestClient(create_app(settings, state, run_checker=False)) as c:
        text = c.get("/metrics").text
    assert {
        "oxp_checks",
        "oxp_check_duration_seconds",
        "callback_events",
        "callback_rejected",
    } <= names(text)


def test_session_gauges_follow_callback_events(settings, state, validator):
    import json

    from tests.conftest import FIXTURES

    app = create_app(settings, state, run_checker=False, validator=validator)
    headers = {"content-type": "application/json"}
    with TestClient(app) as c:
        for name in ("started", "completed"):
            body = (FIXTURES / "valid" / f"topology.session.{name}.json").read_text()
            assert c.post("/callback", content=body, headers=headers).status_code == 200
            text = c.get("/metrics").text
            running, ended = (1, 0) if name == "started" else (0, 1)
            assert f"sessions_running {running}.0" in text and f"sessions_ended {ended}.0" in text
    assert json.loads(body)["session"]["id"] == "s-1"


def test_metrics_exposes_the_state_cache_without_labels(settings, state):
    with TestClient(create_app(settings, state, run_checker=False)) as c:
        text = c.get("/metrics").text
    assert {"state_cache_bytes", "state_cache_entries", "state_cache_evictions"} <= names(text)
    for line in text.splitlines():
        if line.startswith("state_cache_"):
            assert "{" not in line  # no session ids or any other label


def test_state_cache_metrics_follow_the_cache():
    from ioc_ce_security_detections.detection.cache import StateCache
    from ioc_ce_security_detections.metrics import Metrics

    metrics, cache = Metrics(), StateCache(25)
    metrics.bind_cache(cache)
    cache.put("a", object(), 10)
    cache.put("b", object(), 10)
    cache.put("c", object(), 10)  # evicts a
    text = metrics.render().decode()
    assert "state_cache_bytes 20.0" in text
    assert "state_cache_entries 2.0" in text
    assert "state_cache_evictions_total 1.0" in text
    assert "SECRET" not in text
