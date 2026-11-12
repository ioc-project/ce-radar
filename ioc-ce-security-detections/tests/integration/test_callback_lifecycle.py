#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import asyncio
import socket
import threading
import time

import httpx
import uvicorn
from fastapi.testclient import TestClient

from ioc_ce_security_detections.main import create_app
from tests.conftest import FIXTURES

EVENT = (FIXTURES / "valid" / "tool.started.json").read_bytes()
JSON = {"content-type": "application/json"}


def test_callback_accepts_events_while_oxp_requests_are_failing(settings, state, validator):
    async def fast_sleep(_: float) -> None:
        await asyncio.sleep(0.001)  # must yield, or the checker loop starves the event loop

    app = create_app(
        settings,
        state,
        validator=validator,
        transport=httpx.MockTransport(lambda request: httpx.Response(503)),
        sleep=fast_sleep,
    )
    app.state.sessions.apply_event("topology.session.started", "s-1")
    with TestClient(app) as client:
        deadline = time.monotonic() + 5
        while client.get("/health").json()["oxp"]["status"] != "unreachable":
            assert time.monotonic() < deadline, "the failing request never registered"
            time.sleep(0.01)
        assert client.post("/callback", content=EVENT, headers=JSON).status_code == 200


def test_in_flight_post_completes_during_shutdown(settings, state, validator):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    app = create_app(settings, state, run_checker=False, validator=validator)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.02)
    assert server.started

    half = len(EVENT) // 2

    def slow_body():
        yield EVENT[:half]
        server.should_exit = True  # shutdown begins while this request is still arriving
        time.sleep(0.5)
        yield EVENT[half:]

    r = httpx.post(
        f"http://127.0.0.1:{port}/callback", content=slow_body(), headers=JSON, timeout=10
    )
    assert r.status_code == 200
    thread.join(timeout=10)
    assert not thread.is_alive()
