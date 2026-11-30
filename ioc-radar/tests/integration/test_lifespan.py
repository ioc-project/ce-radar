#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import asyncio
import time

import httpx
from fastapi.testclient import TestClient

from ioc_radar.config import Settings
from ioc_radar.main import create_app
from ioc_radar.sessions import STARTED
from ioc_radar.state import HealthState
from tests.fake_scope import FakeScope


def settings(timeout=0.3):
    return Settings(
        _env_file=None,
        scope_api_base_url="http://scope.test",
        check_interval_seconds=30,
        check_timeout_seconds=timeout,
    )


async def fast_sleep(_delay):
    await asyncio.sleep(0.01)


def make_app(handler, timeout=0.3, session="s1"):
    app = create_app(
        settings(timeout),
        HealthState(),
        transport=httpx.MockTransport(handler),
        sleep=fast_sleep,
    )
    if session:
        app.state.sessions.apply_event(STARTED, session)
    return app


def poll(client, predicate, timeout=3.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        body = client.get("/health").json()
        if predicate(body):
            return body
        time.sleep(0.01)
    raise AssertionError(f"condition not met, last body: {body}")


def test_outage_then_recovery_reflected_in_health():
    scope = FakeScope()
    scope.add("s1", 1, 2)
    with TestClient(make_app(scope)) as client:
        poll(client, lambda b: b["scope"]["status"] == "reachable")
        scope.fail["s1"] = httpx.Response(503)
        body = poll(client, lambda b: b["scope"]["status"] == "unreachable")
        assert body["status"] == "alive" and body["scope"]["reason"] == "HTTP 503"
        del scope.fail["s1"]
        poll(client, lambda b: b["scope"]["status"] == "reachable")


def test_health_is_fast_while_a_request_hangs():
    async def handler(request):
        await asyncio.sleep(60)
        return httpx.Response(200)

    with TestClient(make_app(handler, timeout=30)) as client:
        for _ in range(5):
            start = time.monotonic()
            r = client.get("/health")
            assert time.monotonic() - start < 1.0
            assert r.json()["scope"]["status"] == "unknown"
            assert client.get("/metrics").status_code == 200


def test_hung_request_is_recorded_as_timeout_failure():
    async def handler(request):
        await asyncio.sleep(60)
        return httpx.Response(200)

    with TestClient(make_app(handler, timeout=0.1)) as client:
        body = poll(client, lambda b: b["scope"]["status"] == "unreachable")
        assert body["scope"]["reason"] == "timeout after 0.1s"


def test_shutdown_mid_request_cancels_and_releases_client():
    started = []

    async def handler(request):
        started.append(1)
        await asyncio.sleep(60)
        return httpx.Response(200)

    app = make_app(handler, timeout=30)
    with TestClient(app):
        deadline = time.monotonic() + 3
        while not started and time.monotonic() < deadline:
            time.sleep(0.01)
        assert started
        checker = app.state.checker
    assert checker.client.is_closed


def test_service_starts_when_scope_is_unreachable_at_startup():
    def handler(request):
        raise httpx.ConnectError("refused")

    with TestClient(make_app(handler)) as client:
        body = poll(client, lambda b: b["scope"]["status"] == "unreachable")
        assert body["status"] == "alive"


def test_without_sessions_scope_is_never_contacted_and_status_stays_unknown():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200)

    with TestClient(make_app(handler, session=None)) as client:
        time.sleep(0.2)
        body = client.get("/health").json()
    assert seen == []
    assert body["status"] == "alive" and body["scope"] == {
        "status": "unknown",
        "last_check_at": None,
        "reason": None,
    }
