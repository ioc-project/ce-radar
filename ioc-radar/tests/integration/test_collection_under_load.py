#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""SC-006: endpoints stay fast and the callback keeps up while 50 sessions are collected."""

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


async def fast_sleep(_delay):
    await asyncio.sleep(0.005)


def test_callback_and_endpoints_stay_fast_while_fifty_sessions_are_collected(validator):
    scope = FakeScope()
    for n in range(50):
        scope.add(f"load-{n}", 1, 20)
    settings = Settings(_env_file=None, scope_api_base_url="http://scope.test", events_page_size=10)
    app = create_app(
        settings,
        HealthState(),
        validator=validator,
        transport=httpx.MockTransport(scope),
        sleep=fast_sleep,
    )
    started = json.loads((FIXTURES / "valid" / "topology.session.started.json").read_text())
    tool = (FIXTURES / "valid" / "tool.started.json").read_bytes()
    with TestClient(app) as client:
        for n in range(50):
            started["session"]["id"] = f"load-{n}"
            assert (
                client.post("/callback", content=json.dumps(started), headers=HEADERS).status_code
                == 200
            )
        slowest = 0.0
        begin = time.monotonic()
        sent = 0
        while sent < 300:
            t = time.monotonic()
            assert client.post("/callback", content=tool, headers=HEADERS).status_code == 200
            if sent % 20 == 0:
                assert client.get("/health").status_code == 200
                assert client.get("/metrics").status_code == 200
            slowest = max(slowest, time.monotonic() - t)
            sent += 1
        elapsed = time.monotonic() - begin
        assert slowest < 1.0
        assert sent / elapsed >= 100  # events per second
        deadline = time.monotonic() + 5
        store = app.state.sessions
        while time.monotonic() < deadline and any(
            len(store.get(f"load-{n}").events) < 20 for n in range(50)
        ):
            time.sleep(0.01)
        assert all(len(store.get(f"load-{n}").events) == 20 for n in range(50))
