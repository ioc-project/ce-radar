#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Client construction and library integration. Collection behaviour: test_collector.py."""

import httpx
import oxp_client
import pytest
from oxp_client.api.v1 import (
    get_session_events_api_v1_realtime_sessions_session_id_events_get as ep,
)

from ioc_ce_security_detections.checker import OxpChecker
from ioc_ce_security_detections.config import Settings
from ioc_ce_security_detections.sessions import STARTED, SessionStore
from ioc_ce_security_detections.state import HealthState
from tests.fake_oxp import FakeOxp


@pytest.fixture
async def closer():
    checkers = []
    yield checkers.append
    for c in checkers:
        await c.aclose()


def build(oxp, base_url="http://oxp.test:8000", **settings):
    store = SessionStore()
    store.apply_event(STARTED, "s1")
    checker = OxpChecker(
        Settings(_env_file=None, oxp_api_base_url=base_url, **settings),
        HealthState(),
        sessions=store,
        transport=httpx.MockTransport(oxp),
    )
    return checker, store


async def test_tls_verify_flag_is_passed_to_client(closer):
    settings = Settings(_env_file=None, oxp_api_base_url="https://oxp.test", oxp_verify_tls=False)
    checker = OxpChecker(settings, HealthState())
    closer(checker)
    assert checker.verify_tls is False
    assert checker.client._verify_ssl is False


@pytest.mark.parametrize(
    ("base_url", "prefix"),
    [
        ("http://oxp.test:8000", "http://oxp.test:8000/api/v1/"),
        ("http://oxp.test:8000/", "http://oxp.test:8000/api/v1/"),
        ("https://gw.test/oxp", "https://gw.test/oxp/api/v1/"),
        ("https://gw.test/oxp/", "https://gw.test/oxp/api/v1/"),
    ],
)
async def test_requests_go_under_the_configured_base_url(closer, base_url, prefix):
    oxp = FakeOxp()
    checker, _ = build(oxp, base_url=base_url)
    closer(checker)
    await checker.run_round()
    assert str(oxp.requests[0].url).startswith(prefix + "realtime/sessions/s1/events")


async def test_collection_goes_through_oxp_client(closer, monkeypatch):
    calls = []
    original = ep.asyncio_detailed

    async def spy(session_id, **kwargs):
        calls.append((session_id, kwargs["client"]))
        return await original(session_id, **kwargs)

    monkeypatch.setattr(ep, "asyncio_detailed", spy)
    checker, _ = build(FakeOxp())
    closer(checker)
    assert isinstance(checker.client, oxp_client.Client)
    await checker.run_round()
    assert calls == [("s1", checker.client)]


async def test_library_error_reason_is_class_name_only(closer, monkeypatch):
    async def boom(session_id, **kwargs):
        raise oxp_client.errors.UnexpectedStatus(500, b"secret body http://user:pw@host")

    monkeypatch.setattr(ep, "asyncio_detailed", boom)
    checker, _ = build(FakeOxp())
    closer(checker)
    summary = await checker.run_round()
    assert summary.outcome == "failed"
    assert checker._state.latest.reason == "unexpected error: UnexpectedStatus"
    assert "secret" not in checker._state.latest.reason


async def test_an_unparseable_200_is_a_failure(closer):
    checker, store = build(lambda r: httpx.Response(200, json={"unexpected": True}))
    closer(checker)
    summary = await checker.run_round()
    assert summary.outcome == "failed"
    assert checker._state.oxp_status == "unreachable"
    assert len(store.get("s1").events) == 0
