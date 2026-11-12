#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
import asyncio

import httpx

from ioc_ce_security_detections.checker import OxpChecker
from ioc_ce_security_detections.config import Settings
from ioc_ce_security_detections.sessions import STARTED, SessionStore
from ioc_ce_security_detections.state import HealthState
from tests.fake_oxp import FakeOxp


def build(handler, interval=7.0, sleep=None, sessions=("s1",), timeout=0.5):
    settings = Settings(
        _env_file=None,
        oxp_api_base_url="http://oxp.test",
        check_interval_seconds=interval,
        check_timeout_seconds=timeout,
    )
    state = HealthState()
    store = SessionStore()
    for sid in sessions:
        store.apply_event(STARTED, sid)
    delays: list[float] = []

    async def fake_sleep(delay):
        delays.append(delay)
        await asyncio.sleep(0)

    checker = OxpChecker(
        settings,
        state,
        sessions=store,
        transport=httpx.MockTransport(handler),
        sleep=sleep or fake_sleep,
    )
    return checker, state, delays


async def wait_for(predicate, seconds=2.0):
    async with asyncio.timeout(seconds):
        while not predicate():  # noqa: ASYNC110 - polling a plain predicate
            await asyncio.sleep(0.001)


async def test_rounds_repeat_at_configured_interval():
    oxp = FakeOxp()
    checker, _, delays = build(oxp, interval=7.0)
    checker.start()
    await wait_for(lambda: len(oxp.requests) >= 3)
    await checker.stop()
    assert set(delays) == {7.0}


async def test_status_follows_the_latest_request():
    status = {"code": 500}

    checker, state, _ = build(lambda r: httpx.Response(status["code"], json={}))
    checker.start()
    await wait_for(lambda: state.oxp_status == "unreachable")
    status["code"] = 404  # OXP answers again: not unreachable
    await wait_for(lambda: state.oxp_status == "reachable")
    status["code"] = 500
    await wait_for(lambda: state.oxp_status == "unreachable")
    await checker.stop()


async def test_failures_do_not_stop_the_loop():
    calls = []

    def handler(request):
        calls.append(1)
        raise httpx.ConnectError("down")

    checker, state, _ = build(handler)
    checker.start()
    await wait_for(lambda: len(calls) >= 5)
    assert state.oxp_status == "unreachable"
    await checker.stop()


async def test_unexpected_error_in_a_round_does_not_stop_the_loop():
    checker, _, _ = build(FakeOxp())
    runs = []
    real = checker.run_round

    async def flaky():
        runs.append(1)
        if len(runs) == 1:
            raise ValueError("internal bug")
        return await real()

    checker.run_round = flaky  # type: ignore[method-assign]
    checker.start()
    await wait_for(lambda: len(runs) >= 3)
    await checker.stop()


async def test_rounds_never_overlap():
    active = 0
    peak = 0
    done = 0

    async def handler(request):
        nonlocal active, peak, done
        active += 1
        peak = max(peak, active)
        await asyncio.sleep(0.01)  # a round that outlasts several (zero-length) intervals
        active -= 1
        done += 1
        return httpx.Response(404)

    checker, _, _ = build(handler, interval=0.001, sessions=("s1", "s2"))
    checker.start()
    await wait_for(lambda: done >= 4)
    await checker.stop()
    assert peak == 1


async def test_stop_cancels_mid_round_and_closes_client():
    started = asyncio.Event()

    async def handler(request):
        started.set()
        await asyncio.sleep(60)
        return httpx.Response(200)

    checker, _, _ = build(handler, timeout=120)
    checker.start()
    await asyncio.wait_for(started.wait(), 2)
    await asyncio.wait_for(checker.stop(), 2)
    assert checker.client.get_async_httpx_client().is_closed


async def test_stop_without_start_closes_client():
    checker, _, _ = build(FakeOxp())
    await checker.stop()
    assert checker.client.get_async_httpx_client().is_closed
