#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""A session from callback to collection to completion, through the whole app."""

import asyncio
import json
import time

import httpx
from fastapi.testclient import TestClient

from ioc_radar.config import Settings
from ioc_radar.main import create_app
from ioc_radar.state import HealthState
from tests.conftest import FIXTURES
from tests.fake_scope import FakeScope

HEADERS = {"content-type": "application/json"}


def event(kind: str) -> str:
    return (FIXTURES / "valid" / f"topology.session.{kind}.json").read_text()


def metric(client, name: str) -> float:
    for line in client.get("/metrics").text.splitlines():
        if line.startswith(name + " "):
            return float(line.split()[1])
    raise AssertionError(f"{name} not found")


def wait(predicate, timeout=3.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.01)
    raise AssertionError("condition not met")


async def fast_sleep(_delay):
    await asyncio.sleep(0.01)


def test_session_start_collection_and_completion(validator):
    scope = FakeScope()
    settings = Settings(
        _env_file=None,
        scope_api_base_url="http://scope.test",
        check_timeout_seconds=1,
        events_page_size=4,
        event_index_delay_seconds=0.05,
    )
    app = create_app(
        settings,
        HealthState(),
        validator=validator,
        transport=httpx.MockTransport(scope),
        sleep=fast_sleep,
    )
    with TestClient(app) as client:
        time.sleep(0.1)
        assert scope.requests == []  # no sessions: SCOPE is never contacted
        assert client.get("/health").json()["scope"]["status"] == "unknown"

        assert (
            client.post("/callback", content=event("started"), headers=HEADERS).status_code == 200
        )
        assert metric(client, "sessions_running") == 1
        scope.add("s-1", 1, 10)
        store = app.state.sessions
        wait(lambda: len(store.get("s-1").events) == 10)
        assert client.get("/health").json()["scope"]["status"] == "reachable"
        assert metric(client, "collected_events_total") == 10
        assert metric(client, 'collection_rounds_total{outcome="ok"}') >= 1

        scope.add("s-1", 11, 12)
        wait(lambda: len(store.get("s-1").events) == 12)
        assert [e["event_id"] for e in store.get("s-1").events] == [
            f"e{n:06d}" for n in range(1, 13)
        ]

        scope.add("s-1", 13, 13)
        assert (
            client.post("/callback", content=event("completed"), headers=HEADERS).status_code == 200
        )
        assert metric(client, "sessions_running") == 0 and metric(client, "sessions_ended") == 1
        wait(lambda: len(store.get("s-1").events) == 13 and not store.get("s-1").final_pending)

        seen = len(scope.requests)
        time.sleep(0.2)
        assert len(scope.requests) == seen  # an ended, fully collected session is not asked again
        text = client.get("/metrics").text + json.dumps(client.get("/health").json())
        assert "SECRET" not in text


def test_new_session_unknown_to_scope_is_not_reported_as_an_outage(validator):
    scope = FakeScope()  # answers 404 for s-1 until events exist
    settings = Settings(_env_file=None, scope_api_base_url="http://scope.test")
    app = create_app(
        settings,
        HealthState(),
        validator=validator,
        transport=httpx.MockTransport(scope),
        sleep=fast_sleep,
    )
    with TestClient(app) as client:
        client.post("/callback", content=event("started"), headers=HEADERS)
        wait(lambda: len(scope.requests) >= 3)
        body = client.get("/health").json()
        assert body["scope"]["status"] == "reachable" and body["scope"]["reason"] is None
        scope.add("s-1", 1, 2)
        wait(lambda: len(app.state.sessions.get("s-1").events) == 2)
