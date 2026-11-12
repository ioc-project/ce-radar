#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""SC-003 and SC-004: a sustained 100 events/s while health and metrics stay responsive."""

import asyncio
import time

import httpx

from ioc_ce_security_detections.main import create_app
from tests.conftest import FIXTURES

RATE = 100
SECONDS = 10
EVENT = (FIXTURES / "valid" / "tool.started.json").read_bytes()
JSON = {"content-type": "application/json"}


async def test_sustained_rate_keeps_acknowledgements_and_probes_fast(settings, state, validator):
    app = create_app(settings, state, run_checker=False, validator=validator)
    transport = httpx.ASGITransport(app=app)
    ack_times: list[float] = []
    probe_times: list[float] = []

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:

        async def post() -> None:
            start = time.perf_counter()
            r = await client.post("/callback", content=EVENT, headers=JSON)
            ack_times.append(time.perf_counter() - start)
            assert r.status_code == 200

        async def probe() -> None:
            for path in ("/health", "/metrics"):
                start = time.perf_counter()
                r = await client.get(path)
                probe_times.append(time.perf_counter() - start)
                assert r.status_code == 200

        tasks = []
        t0 = time.perf_counter()
        for i in range(RATE * SECONDS):
            tasks.append(asyncio.create_task(post()))
            if i % RATE == 0:
                tasks.append(asyncio.create_task(probe()))
            # pace to RATE events per second
            delay = t0 + (i + 1) / RATE - time.perf_counter()
            if delay > 0:
                await asyncio.sleep(delay)
        await asyncio.gather(*tasks)

    assert len(ack_times) == RATE * SECONDS
    assert max(ack_times) < 1.0
    assert max(probe_times) < 1.0
