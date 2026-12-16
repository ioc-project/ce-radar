#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Client construction and library integration. Collection behaviour: test_collector.py."""

import httpx
import pytest

from ioc_radar.checker import ScopeChecker
from ioc_radar.config import Settings
from ioc_radar.scope_api import ScopeApi
from ioc_radar.sessions import STARTED, SessionLimits, SessionStore
from ioc_radar.state import HealthState
from tests.fake_scope import FakeScope


@pytest.fixture
async def closer():
    checkers = []
    yield checkers.append
    for c in checkers:
        await c.aclose()


def build(scope, base_url="http://scope.test:8000", **settings):
    store = SessionStore()
    store.apply_event(STARTED, "s1")
    checker = ScopeChecker(
        Settings(_env_file=None, scope_api_base_url=base_url, **settings),
        HealthState(),
        sessions=store,
        transport=httpx.MockTransport(scope),
    )
    return checker, store


async def test_tls_verify_flag_is_passed_to_client(closer):
    settings = Settings(
        _env_file=None, scope_api_base_url="https://scope.test", scope_verify_tls=False
    )
    checker = ScopeChecker(settings, HealthState())
    closer(checker)
    assert checker.verify_tls is False
    assert checker.client.verify_tls is False


@pytest.mark.parametrize(
    ("base_url", "prefix"),
    [
        ("http://scope.test:8000", "http://scope.test:8000/api/v1/"),
        ("http://scope.test:8000/", "http://scope.test:8000/api/v1/"),
        ("https://gw.test/scope", "https://gw.test/scope/api/v1/"),
        ("https://gw.test/scope/", "https://gw.test/scope/api/v1/"),
    ],
)
async def test_requests_go_under_the_configured_base_url(closer, base_url, prefix):
    scope = FakeScope()
    checker, _ = build(scope, base_url=base_url)
    closer(checker)
    await checker.run_round()
    assert str(scope.requests[0].url).startswith(prefix + "realtime/sessions/s1/events")


async def test_collection_goes_through_scope_api(closer, monkeypatch):
    calls = []
    original = ScopeApi.get_session_events

    async def spy(self, session_id, **kwargs):
        calls.append((session_id, self))
        return await original(self, session_id, **kwargs)

    monkeypatch.setattr(ScopeApi, "get_session_events", spy)
    checker, _ = build(FakeScope())
    closer(checker)
    assert isinstance(checker.client, ScopeApi)
    await checker.run_round()
    assert calls == [("s1", checker.client)]


async def test_library_error_reason_is_class_name_only(closer, monkeypatch):
    async def boom(self, session_id, **kwargs):
        raise RuntimeError("secret body http://user:pw@host")

    monkeypatch.setattr(ScopeApi, "get_session_events", boom)
    checker, _ = build(FakeScope())
    closer(checker)
    summary = await checker.run_round()
    assert summary.outcome == "failed"
    assert checker._state.latest.reason == "unexpected error: RuntimeError"
    assert "secret" not in checker._state.latest.reason


async def test_an_unparseable_200_is_a_failure(closer):
    checker, store = build(lambda r: httpx.Response(200, json={"unexpected": True}))
    closer(checker)
    summary = await checker.run_round()
    assert summary.outcome == "failed"
    assert checker._state.scope_status == "unreachable"
    assert len(store.get("s1").events) == 0


async def test_a_session_with_limits_asks_for_its_own_page_size(closer):
    scope = FakeScope()
    scope.add("s1", 1, 6)
    checker, store = build(scope, events_page_size=500)
    closer(checker)
    store.set_limits("s1", SessionLimits(100, 2, 0.0, 86_400.0, "application", "item"))
    await checker.run_round()
    assert {q["limit"] for q in scope.queries()} == {"2"}
    assert len(store.get("s1").events) == 6


async def test_a_session_without_limits_asks_for_the_server_wide_page_size(closer):
    scope = FakeScope()
    scope.add("s1", 1, 3)
    checker, store = build(scope, events_page_size=7)
    closer(checker)
    await checker.run_round()
    assert {q["limit"] for q in scope.queries()} == {"7"}
