#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
from datetime import UTC, datetime

import httpx
from prometheus_client.parser import text_string_to_metric_families

from ioc_ce_security_detections.checker import OxpChecker
from ioc_ce_security_detections.config import Settings
from ioc_ce_security_detections.metrics import Metrics
from ioc_ce_security_detections.state import CheckResult, HealthState


def samples(metrics: Metrics) -> dict[tuple[str, tuple[tuple[str, str], ...]], float]:
    out = {}
    for family in text_string_to_metric_families(metrics.render().decode()):
        for s in family.samples:
            out[(s.name, tuple(sorted(s.labels.items())))] = s.value
    return out


def result(success: bool, duration=0.2, at=None) -> CheckResult:
    return CheckResult(
        checked_at=at or datetime(2026, 10, 14, 12, 0, tzinfo=UTC),
        success=success,
        duration_seconds=duration,
        reason=None if success else "HTTP 500",
    )


def val(s, name, **labels):
    return s[(name, tuple(sorted(labels.items())))]


def test_before_any_check_counts_are_zero_and_gauges_absent():
    s = samples(Metrics())
    assert val(s, "oxp_checks_total", outcome="success") == 0
    assert val(s, "oxp_checks_total", outcome="failure") == 0
    assert val(s, "oxp_check_duration_seconds_count") == 0
    assert not [k for k in s if k[0] == "oxp_up"]
    assert not [k for k in s if k[0] == "oxp_last_success_timestamp_seconds"]


def test_counts_split_by_outcome():
    m = Metrics()
    for ok in (True, True, False):
        m.record(result(ok))
    s = samples(m)
    assert val(s, "oxp_checks_total", outcome="success") == 2
    assert val(s, "oxp_checks_total", outcome="failure") == 1


def test_duration_histogram_observes_each_check():
    m = Metrics()
    m.record(result(True, duration=0.25))
    m.record(result(False, duration=1.5))
    s = samples(m)
    assert val(s, "oxp_check_duration_seconds_count") == 2
    assert val(s, "oxp_check_duration_seconds_sum") == 1.75


def test_oxp_up_follows_latest_check():
    m = Metrics()
    m.record(result(True))
    assert val(samples(m), "oxp_up") == 1
    m.record(result(False))
    assert val(samples(m), "oxp_up") == 0


def test_last_success_timestamp_only_moves_on_success():
    m = Metrics()
    t1 = datetime(2026, 10, 14, 12, 0, tzinfo=UTC)
    t2 = datetime(2026, 10, 14, 12, 5, tzinfo=UTC)
    m.record(result(False, at=t1))
    assert not [k for k in samples(m) if k[0] == "oxp_last_success_timestamp_seconds"]
    m.record(result(True, at=t1))
    m.record(result(False, at=t2))
    assert val(samples(m), "oxp_last_success_timestamp_seconds") == t1.timestamp()


def test_series_count_does_not_grow_with_failures():
    m = Metrics()
    m.record(result(False))
    before = len(samples(m))
    for _ in range(2000):
        m.record(result(False))
    assert len(samples(m)) == before


async def test_checker_records_each_request_in_metrics():
    from ioc_ce_security_detections.sessions import STARTED, SessionStore
    from tests.fake_oxp import FakeOxp

    m = Metrics()
    settings = Settings(_env_file=None, oxp_api_base_url="http://oxp.test")
    oxp = FakeOxp()
    oxp.add("s1", 1, 2)
    store = SessionStore()
    store.apply_event(STARTED, "s1")
    checker = OxpChecker(
        settings, HealthState(), sessions=store, metrics=m, transport=httpx.MockTransport(oxp)
    )
    await checker.run_round()
    oxp.fail["s1"] = httpx.Response(500)
    await checker.run_round()
    await checker.aclose()
    s = samples(m)
    assert val(s, "oxp_checks_total", outcome="success") == 1
    assert val(s, "oxp_checks_total", outcome="failure") == 1
    assert val(s, "oxp_up") == 0
    assert val(s, "collection_rounds_total", outcome="ok") == 1
    assert val(s, "collection_rounds_total", outcome="failed") == 1
    assert val(s, "collected_events_total") == 2
    assert val(s, "sessions_running") == 0  # the store is not bound to this Metrics
