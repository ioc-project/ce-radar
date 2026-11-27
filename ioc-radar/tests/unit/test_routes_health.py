#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import httpx
import pytest
from fastapi.testclient import TestClient

from ioc_radar.config import Settings
from ioc_radar.main import create_app
from ioc_radar.state import HealthState
from tests.conftest import make_result


@pytest.fixture
def client(settings, state):
    app = create_app(settings, state, run_checker=False)
    with TestClient(app) as c:
        yield c


def test_alive_and_unknown_before_first_check(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {
        "status": "alive",
        "scope": {"status": "unknown", "last_check_at": None, "reason": None},
    }


def test_reachable_reports_time(client, state):
    state.update(make_result(True))
    body = client.get("/health").json()
    assert body["status"] == "alive"
    assert body["scope"]["status"] == "reachable"
    assert body["scope"]["last_check_at"].startswith("2026-10-14T12:00:30")
    assert body["scope"]["reason"] is None


def test_unreachable_still_alive_with_reason(client, state):
    state.update(make_result(False, "HTTP 500"))
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "alive"
    assert body["scope"]["status"] == "unreachable"
    assert body["scope"]["reason"] == "HTTP 500"
    assert body["scope"]["last_check_at"] is not None


def test_health_makes_no_outbound_call(settings, state, monkeypatch):
    async def boom(*a, **k):
        raise AssertionError("outbound call from /health")

    monkeypatch.setattr(httpx.AsyncClient, "send", boom)
    app = create_app(settings, state, run_checker=False)
    with TestClient(app) as c:
        assert c.get("/health").status_code == 200


def test_health_is_unchanged_by_an_idle_round_and_by_a_client_error():
    import asyncio

    import httpx

    from ioc_radar.checker import ScopeChecker
    from ioc_radar.sessions import STARTED, SessionStore

    async def run():
        settings = Settings(_env_file=None, scope_api_base_url="http://scope.test")
        state, store, code = HealthState(), SessionStore(), {"v": 200}

        def handler(request):
            if code["v"] == 200:
                return httpx.Response(
                    200, json={"session_id": "s1", "events": [], "has_more": False}
                )
            return httpx.Response(code["v"], json={})

        checker = ScopeChecker(
            settings, state, sessions=store, transport=httpx.MockTransport(handler)
        )
        await checker.run_round()  # idle
        assert (state.latest, state.scope_status) == (None, "unknown")
        store.apply_event(STARTED, "s1")
        await checker.run_round()
        assert state.scope_status == "reachable"
        first = state.latest
        code["v"] = 422
        store.get("s1").cursor = "x"
        await checker.run_round()
        assert state.scope_status == "reachable" and state.latest.reason is None
        code["v"] = 503
        await checker.run_round()
        assert state.scope_status == "unreachable" and state.latest.reason == "HTTP 503"
        await checker.aclose()
        return first

    assert asyncio.run(run()).success is True
