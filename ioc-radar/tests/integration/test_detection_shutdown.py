#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Stopping waits a bounded time for a detector run in flight, then abandons it."""

import asyncio
import threading
import time

from ioc_radar.sessions import COMPLETED
from tests.detection_fakes import debate
from tests.unit.test_collector import Rig


async def started(r: Rig) -> None:
    for _ in range(500):
        if r.detector.calls:
            return
        await asyncio.sleep(0.01)
    raise AssertionError("the detector never started")


async def test_stop_returns_within_the_bound_and_the_abandoned_run_writes_nothing():
    r = Rig(detector_shutdown_seconds=0.2)
    r.detector.block = threading.Event()
    try:
        r.start("s1")
        r.scope.events["s1"] = debate(["a", "b"], 2, session="s1")
        r.checker.start()
        await started(r)
        begin = time.monotonic()
        await r.checker.stop()
        elapsed = time.monotonic() - begin
        assert 0.15 <= elapsed < 1.5  # waited for the bound, not for the 30 s block
        r.detector.block.set()  # the abandoned thread finishes late
        await asyncio.sleep(0.1)
        assert r.scope.stored_by_kind("state") == [] and r.scope.stored_by_kind("output") == []
    finally:
        r.detector.block.set()


async def test_a_run_that_finishes_within_the_bound_is_recorded():
    # One round only (an ended session), so the call in flight is the whole run.
    r = Rig(detector_shutdown_seconds=5)
    r.detector.block = threading.Event()
    try:
        r.start("s1")
        r.store.apply_event(COMPLETED, "s1")
        r.scope.events["s1"] = debate(["a", "b"], 1, session="s1")
        r.checker.start()
        await started(r)
        asyncio.get_running_loop().call_later(0.1, r.detector.block.set)
        await r.checker.stop()
        assert len(r.scope.stored_by_kind("output")) == 1
    finally:
        r.detector.block.set()


async def test_stop_without_a_run_in_flight_returns_at_once():
    r = Rig(detector_shutdown_seconds=5)
    r.checker.start()
    begin = time.monotonic()
    await r.checker.stop()
    assert time.monotonic() - begin < 1
