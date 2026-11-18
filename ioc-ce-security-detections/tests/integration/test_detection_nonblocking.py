#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""SC-006: endpoints stay fast and the callback keeps up while a detector run is in progress."""

import asyncio
import json
import time

import httpx
from fastapi.testclient import TestClient

from ioc_ce_security_detections.config import Settings
from ioc_ce_security_detections.main import create_app
from ioc_ce_security_detections.state import HealthState
from tests.conftest import FIXTURES
from tests.detection_fakes import FakeDetector, debate
from tests.fake_oxp import FakeOxp

HEADERS = {"content-type": "application/json"}


async def fast_sleep(_delay):
    await asyncio.sleep(0.005)


def wait_for(predicate, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.01)
    return False


def test_endpoints_and_the_callback_stay_fast_while_the_detector_is_blocked(validator):
    oxp = FakeOxp()
    oxp.events["s1"] = debate(["a", "b"], 2, session="s1")
    detector = FakeDetector()
    import threading

    detector.block = threading.Event()
    settings = Settings(
        _env_file=None, oxp_api_base_url="http://oxp.test", detector_shutdown_seconds=0.1
    )
    app = create_app(
        settings,
        HealthState(),
        validator=validator,
        transport=httpx.MockTransport(oxp),
        sleep=fast_sleep,
        detector=detector,
    )
    started = json.loads((FIXTURES / "valid" / "topology.session.started.json").read_text())
    started["session"]["id"] = "s1"
    tool = (FIXTURES / "valid" / "tool.started.json").read_bytes()
    notification = {
        "event_type": "mas.updated",
        "mas_id": "m1",
        "timestamp": "2026-11-11T10:00:00Z",
    }
    try:
        with TestClient(app) as client:
            assert (
                client.post("/callback", content=json.dumps(started), headers=HEADERS).status_code
                == 200
            )
            assert wait_for(lambda: bool(detector.calls)), "the detector never started"
            slowest = 0.0
            begin = time.monotonic()
            sent = 0
            while sent < 200:
                t = time.monotonic()
                assert client.post("/callback", content=tool, headers=HEADERS).status_code == 200
                if sent % 20 == 0:
                    assert client.get("/health").status_code == 200
                    assert client.get("/metrics").status_code == 200
                    assert client.post("/notification", json=notification).status_code == 200
                slowest = max(slowest, time.monotonic() - t)
                sent += 1
            elapsed = time.monotonic() - begin
            assert not detector.block.is_set()  # still blocked the whole time
            assert slowest < 1.0
            assert sent / elapsed >= 100  # events per second
    finally:
        detector.block.set()
