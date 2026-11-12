#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""SC-005: a long outage must not grow stored state or metric series."""

import asyncio

import httpx
from prometheus_client.parser import text_string_to_metric_families

from ioc_ce_security_detections.checker import OxpChecker
from ioc_ce_security_detections.config import Settings
from ioc_ce_security_detections.metrics import Metrics
from ioc_ce_security_detections.sessions import STARTED, SessionStore
from ioc_ce_security_detections.state import HealthState

ROUNDS = 5000  # a 24 h outage at the default 30 s interval is 2880 rounds


def series(metrics: Metrics) -> int:
    return sum(len(f.samples) for f in text_string_to_metric_families(metrics.render().decode()))


async def test_five_thousand_failed_rounds_keep_state_and_series_constant():
    def down(request):
        raise httpx.ConnectError("refused")

    delays = []

    async def no_delay_sleep(delay):
        delays.append(delay)
        await asyncio.sleep(0)

    metrics, state = Metrics(), HealthState()
    settings = Settings(_env_file=None, oxp_api_base_url="http://oxp.test")
    store = SessionStore()
    metrics.bind_sessions(store)
    store.apply_event(STARTED, "s1")
    checker = OxpChecker(
        settings,
        state,
        sessions=store,
        metrics=metrics,
        transport=httpx.MockTransport(down),
        sleep=no_delay_sleep,
    )
    await checker.run_round()
    series_after_one = series(metrics)

    checker.start()
    async with asyncio.timeout(30):
        while len(delays) < ROUNDS:  # noqa: ASYNC110
            await asyncio.sleep(0)
    await checker.stop()

    assert series(metrics) == series_after_one
    assert state.oxp_status == "unreachable"
    assert state.latest is not None and state.latest.reason == "connection error: ConnectError"
    assert store.get("s1").events.maxlen is not None and len(store.get("s1").events) == 0
    count = next(
        s.value
        for f in text_string_to_metric_families(metrics.render().decode())
        for s in f.samples
        if s.name == "oxp_checks_total" and s.labels == {"outcome": "failure"}
    )
    assert count >= ROUNDS
