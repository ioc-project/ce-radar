#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""A new session is collected with its application's stored settings (feature
026-app-config-per-session), end to end with a fake SCOPE: the checker, the session store,
the resolver and the shared MAS id cache."""

import httpx
import pytest

from ioc_radar.checker import ScopeChecker
from ioc_radar.config import Settings
from ioc_radar.mas_id import MasIdCache
from ioc_radar.metrics import Metrics
from ioc_radar.session_settings import SessionSettingsResolver
from ioc_radar.sessions import STARTED, SessionStore
from ioc_radar.state import HealthState
from ioc_radar.store import build_config_item, item_namespace
from tests.fake_scope import FakeScope

CE_ID = "bbb8abd7-982b-4d07-908d-bc0204930d30"
MAS_A = "f595381b-0605-450d-a83f-b3ece137a6c6"
MAS_B = "0a0a0a0a-0605-450d-a83f-b3ece137a6c6"
CONFIG_NS = item_namespace("config")
ITEM = {
    "max_events_per_session": 4,
    "events_page_size": 2,
    "event_index_delay_seconds": 0,
    "running_session_max_age_seconds": 600,
}


@pytest.fixture
async def closer():
    checkers = []
    yield checkers.append
    for c in checkers:
        await c.aclose()


def spans_scope() -> FakeScope:
    scope = FakeScope()
    scope.serve_spans = True
    return scope


def put(scope: FakeScope, mas_id: str, value) -> None:
    body = build_config_item(CE_ID, mas_id, value, mas_id).to_dict()
    scope.stored_write(body)


def build(scope, *, with_resolver=True, **settings):
    settings = Settings(
        _env_file=None,
        scope_api_base_url="http://scope.test:8000",
        events_page_size=3,
        **settings,
    )
    metrics = Metrics()
    sessions = SessionStore(
        settings.max_ended_sessions,
        settings.max_events_per_session,
        settings.running_session_max_age_seconds,
    )
    resolver = (
        SessionSettingsResolver(
            settings, lambda: CE_ID, MasIdCache(settings.mas_id_cache_size, 10.0), metrics
        )
        if with_resolver
        else None
    )
    checker = ScopeChecker(
        settings,
        HealthState(),
        sessions=sessions,
        metrics=metrics,
        transport=httpx.MockTransport(scope),
        session_settings=resolver,
    )
    return checker, sessions, metrics


def limits_of(scope: FakeScope, session_id: str) -> list[str]:
    return [
        q["limit"]
        for r, q in zip(scope.requests, scope.queries(), strict=True)
        if f"/sessions/{session_id}/" in r.url.path
    ]


async def test_a_session_follows_its_applications_item_and_another_does_not(closer):
    scope = spans_scope()
    scope.application_ids.update({"sa": MAS_A, "sb": MAS_B})
    put(scope, MAS_A, ITEM)
    scope.add("sa", 1, 8)
    scope.add("sb", 1, 8)
    checker, sessions, metrics = build(scope)
    closer(checker)
    sessions.apply_event(STARTED, "sa")
    sessions.apply_event(STARTED, "sb")
    await checker.run_round()

    a, b = sessions.get("sa"), sessions.get("sb")
    assert (a.limits.source, a.limits.reason) == ("application", "item")
    assert (b.limits.source, b.limits.reason) == ("server", "no_item")
    # The first page is asked for with the server-wide size; the item's applies from the next.
    assert limits_of(scope, "sa")[0] == "3" and set(limits_of(scope, "sa")[1:]) == {"2"}
    assert set(limits_of(scope, "sb")) == {"3"}
    assert len(a.events) == 4 and a.events_dropped is True  # the item's cap of 4
    assert len(b.events) == 8 and b.events_dropped is False


async def test_an_edit_applies_to_the_next_session_not_to_one_already_chosen(closer):
    scope = spans_scope()
    scope.application_ids.update({"s1": MAS_A, "s2": MAS_A})
    put(scope, MAS_A, ITEM)
    scope.add("s1", 1, 3)
    checker, sessions, _ = build(scope)
    closer(checker)
    sessions.apply_event(STARTED, "s1")
    await checker.run_round()
    assert sessions.get("s1").limits.max_events == 4

    put(scope, MAS_A, {**ITEM, "max_events_per_session": 2})
    scope.add("s1", 4, 6)
    scope.add("s2", 1, 6)
    sessions.apply_event(STARTED, "s2")
    await checker.run_round()
    assert sessions.get("s1").limits.max_events == 4  # fixed for its life
    assert sessions.get("s2").limits.max_events == 2


async def test_the_lookup_and_the_read_happen_once_per_session_across_pages_and_rounds(closer):
    scope = spans_scope()
    scope.application_ids["s1"] = MAS_A
    put(scope, MAS_A, ITEM)
    scope.add("s1", 1, 9)
    checker, sessions, _ = build(scope)
    closer(checker)
    sessions.apply_event(STARTED, "s1")
    scope.store_read_namespaces.clear()
    await checker.run_round()
    scope.add("s1", 10, 12)
    await checker.run_round()
    assert len(scope.span_requests) == 1
    assert scope.reads_of("config") == 2  # the item, then `default` (the item has no enforcement)


@pytest.mark.parametrize("case", ["no_id", "no_item", "store_down", "bad_field", "bad_item"])
async def test_every_fallback_still_collects_the_session_to_its_end(closer, case):
    scope = spans_scope()
    scope.add("s1", 1, 7)
    if case != "no_id":
        scope.application_ids["s1"] = MAS_A
    if case == "bad_field":
        put(scope, MAS_A, {**ITEM, "events_page_size": "x", "max_events_per_session": 1000})
    if case == "bad_item":
        put(scope, MAS_A, "nonsense")
    if case == "store_down":
        scope.fail_store = httpx.Response(503)
    checker, sessions, metrics = build(scope)
    closer(checker)
    sessions.apply_event(STARTED, "s1")
    summary = await checker.run_round()
    assert summary.outcome == "ok"
    assert len(sessions.get("s1").events) == 7
    assert sessions.get("s1").limits is not None
    assert sessions.get("s1").events_dropped is False


async def test_a_failed_application_lookup_leaves_the_session_on_the_server_values_and_retries(
    closer,
):
    scope = spans_scope()
    scope.application_ids["s1"] = MAS_A
    put(scope, MAS_A, ITEM)
    scope.add("s1", 1, 3)
    checker, sessions, _ = build(scope)
    closer(checker)
    sessions.apply_event(STARTED, "s1")

    # The first lookup fails: the span endpoint answers 500 once.
    original = scope._spans
    answers = iter([httpx.Response(500)])

    def flaky(request):
        scope.span_requests.append(request)
        return next(answers, None) or original(request)

    scope._spans = flaky
    await checker.run_round()
    assert sessions.get("s1").limits is None and len(sessions.get("s1").events) == 3
    scope.add("s1", 4, 5)
    await checker.run_round()
    assert sessions.get("s1").limits is not None
    assert sessions.get("s1").limits.reason == "item"


async def test_with_no_item_differences_collection_is_what_it_was_without_the_feature(closer):
    results = []
    for with_resolver in (False, True):
        scope = spans_scope()
        scope.application_ids["s1"] = MAS_A
        scope.add("s1", 1, 8)
        checker, sessions, _ = build(scope, with_resolver=with_resolver)
        closer(checker)
        sessions.apply_event(STARTED, "s1")
        await checker.run_round()
        results.append(
            (
                [e["event_id"] for e in sessions.get("s1").events],
                [q["limit"] for q in scope.queries()],
            )
        )
    assert results[0] == results[1]


async def test_the_app_wires_one_mas_id_cache_into_the_resolver_and_detection():
    from ioc_radar.main import create_app
    from tests.detection_fakes import FakeDetector, FakeStore

    settings = Settings(_env_file=None, scope_api_base_url="http://scope.test:8000")
    app = create_app(
        settings,
        run_checker=True,
        detector=FakeDetector(),
        transport=httpx.MockTransport(FakeStore()),
    )
    async with app.router.lifespan_context(app):
        checker = app.state.checker
        assert isinstance(checker._session_settings, SessionSettingsResolver)
        assert checker._session_settings._mas_ids is checker._detection._mas_ids


async def test_nothing_of_the_events_or_the_item_is_logged_or_put_in_a_metric(closer, caplog):
    import logging

    from prometheus_client import generate_latest

    scope = spans_scope()
    scope.application_ids["s1"] = MAS_A
    put(scope, MAS_A, {**ITEM, "events_page_size": "SECRET-ITEM-VALUE"})
    scope.add("s1", 1, 5)
    checker, sessions, metrics = build(scope)
    closer(checker)
    sessions.apply_event(STARTED, "s1")
    with caplog.at_level(logging.DEBUG):
        await checker.run_round()
    logs = caplog.text
    assert "Session settings:" in logs
    assert "SECRET-INPUT" not in logs and "SECRET-OUTPUT" not in logs
    assert "SECRET-ITEM-VALUE" not in logs
    exposed = generate_latest(metrics.registry).decode()
    assert "SECRET" not in exposed and MAS_A not in exposed
