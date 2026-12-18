#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Choosing the limits of a new session from its application's stored item (feature
026-app-config-per-session): the four per-session tunables, the fallbacks, the metric and
the log lines."""

import asyncio
import logging

import httpx
import pytest
from prometheus_client import generate_latest

from ioc_radar.config import Settings
from ioc_radar.mas_id import MasIdCache
from ioc_radar.metrics import SESSION_SETTINGS_OUTCOMES, Metrics
from ioc_radar.scope_api import ScopeApi
from ioc_radar.session_settings import SESSION_FIELDS, SessionSettingsResolver
from ioc_radar.store import build_config_item, write_item
from tests.detection_fakes import FakeStore

CE_ID = "bbb8abd7-982b-4d07-908d-bc0204930d30"
MAS_A = "f595381b-0605-450d-a83f-b3ece137a6c6"
MAS_B = "0a0a0a0a-0605-450d-a83f-b3ece137a6c6"
SERVER = {
    "max_events_per_session": 1000,
    "events_page_size": 100,
    "event_index_delay_seconds": 3,
    "running_session_max_age_seconds": 600,
}
ITEM = {
    "max_events_per_session": 50,
    "events_page_size": 10,
    "event_index_delay_seconds": 9,
    "running_session_max_age_seconds": 60,
}
LOWER = {
    "check_interval_seconds": 1,
    "check_timeout_seconds": 1,
    "max_ended_sessions": 1,
}


def build(store, *, ce_id=CE_ID, **overrides):
    settings = Settings(
        _env_file=None, scope_api_base_url="http://scope.test:8000", **{**SERVER, **overrides}
    )
    client = ScopeApi("http://scope.test:8000", 10.0, transport=httpx.MockTransport(store))
    metrics = Metrics()
    cache = MasIdCache(settings.mas_id_cache_size, 10.0)
    resolver = SessionSettingsResolver(settings, lambda: ce_id, cache, metrics)
    return resolver, client, metrics, settings


async def put_item(client, settings, mas_id, value):
    assert (
        await write_item(client, settings, build_config_item(CE_ID, mas_id, value, mas_id)) is None
    )


def count(metrics, source, reason):
    return (
        metrics.registry.get_sample_value(
            "session_settings_total", {"source": source, "reason": reason}
        )
        or 0.0
    )


def total(metrics):
    return sum(count(metrics, s, r) for s, r in SESSION_SETTINGS_OUTCOMES)


def server_limits(limits):
    return (
        limits.max_events,
        limits.events_page_size,
        limits.index_delay_seconds,
        limits.max_running_age_seconds,
    )


def test_the_fields_are_the_four_per_session_tunables_and_the_always_block_list():
    assert set(SESSION_FIELDS) == set(SERVER) | {"always_block_agents"}


# ---- User Story 1 ----


async def test_an_item_with_four_valid_values_gives_those_values():
    store = FakeStore()
    store.application_ids["s1"] = MAS_A
    resolver, client, metrics, settings = build(store)
    await put_item(client, settings, MAS_A, {**ITEM, **LOWER})
    limits = await resolver.resolve(client, "s1", [])
    assert server_limits(limits) == (50, 10, 9, 60)
    assert (limits.source, limits.reason) == ("application", "item")
    assert count(metrics, "application", "item") == 1


async def test_only_the_four_per_session_fields_are_read():
    store = FakeStore()
    store.application_ids["s1"] = MAS_A
    resolver, client, _, settings = build(store)
    await put_item(client, settings, MAS_A, {**ITEM, **LOWER})
    limits = await resolver.resolve(client, "s1", [])
    assert not hasattr(limits, "check_interval_seconds")
    assert settings.check_interval_seconds != 1  # the item's loop-wide values change nothing


async def test_two_applications_resolve_independently():
    store = FakeStore()
    store.application_ids.update({"sa": MAS_A, "sb": MAS_B})
    resolver, client, _, settings = build(store)
    await put_item(client, settings, MAS_A, ITEM)
    await put_item(client, settings, MAS_B, {**ITEM, "events_page_size": 20})
    assert server_limits(await resolver.resolve(client, "sa", [])) == (50, 10, 9, 60)
    assert server_limits(await resolver.resolve(client, "sb", [])) == (50, 20, 9, 60)


async def test_reading_never_writes():
    store = FakeStore()
    store.application_ids["s1"] = MAS_A
    resolver, client, _, settings = build(store)
    await put_item(client, settings, MAS_A, ITEM)
    writes = len(store.writes)
    await resolver.resolve(client, "s1", [])
    await resolver.resolve(client, "s1", [])
    assert len(store.writes) == writes


# ---- User Story 2: fallbacks ----


@pytest.mark.parametrize(
    ("application", "reason", "ce_id"),
    [
        (None, "no_application", CE_ID),  # a start span without an application id
        ("default", "no_application", CE_ID),  # the reserved key never selects an item
        (MAS_A, "no_ce_id", None),
    ],
)
async def test_no_application_or_no_ce_id_gives_the_server_values(application, reason, ce_id):
    store = FakeStore()
    if application:
        store.application_ids["s1"] = application
    resolver, client, metrics, settings = build(store, ce_id=ce_id)
    await put_item(client, settings, "default", ITEM)  # an item named default is never used
    limits = await resolver.resolve(client, "s1", [])
    assert server_limits(limits) == (1000, 100, 3, 600)
    assert (limits.source, limits.reason) == ("server", reason)
    assert count(metrics, "server", reason) == 1


async def test_an_application_without_an_item_gives_the_server_values():
    store = FakeStore()
    store.application_ids["s1"] = MAS_A
    resolver, client, metrics, _ = build(store)
    limits = await resolver.resolve(client, "s1", [])
    assert server_limits(limits) == (1000, 100, 3, 600)
    assert limits.reason == "no_item"
    assert count(metrics, "server", "no_item") == 1


async def test_an_item_that_is_not_an_object_gives_the_server_values():
    store = FakeStore()
    store.application_ids["s1"] = MAS_A
    resolver, client, metrics, settings = build(store)
    await put_item(client, settings, MAS_A, [1, 2, 3])
    limits = await resolver.resolve(client, "s1", [])
    assert server_limits(limits) == (1000, 100, 3, 600) and limits.reason == "invalid_item"
    assert count(metrics, "server", "invalid_item") == 1


async def test_one_unusable_field_falls_back_alone():
    store = FakeStore()
    store.application_ids["s1"] = MAS_A
    resolver, client, metrics, settings = build(store)
    await put_item(client, settings, MAS_A, {**ITEM, "events_page_size": "x"})
    writes = len(store.writes)
    limits = await resolver.resolve(client, "s1", [])
    assert server_limits(limits) == (50, 100, 9, 60)
    assert (limits.source, limits.reason) == ("mixed", "invalid_value")
    assert count(metrics, "mixed", "invalid_value") == 1
    assert len(store.writes) == writes  # the item is not repaired


async def test_a_value_outside_its_range_is_unusable():
    store = FakeStore()
    store.application_ids["s1"] = MAS_A
    resolver, client, _, settings = build(store)
    await put_item(client, settings, MAS_A, {**ITEM, "max_events_per_session": -5})
    limits = await resolver.resolve(client, "s1", [])
    assert limits.max_events == 1000 and limits.events_page_size == 10


async def test_a_missing_field_takes_the_server_value_without_complaint(caplog):
    store = FakeStore()
    store.application_ids["s1"] = MAS_A
    resolver, client, _, settings = build(store)
    item = dict(ITEM)
    del item["event_index_delay_seconds"]
    await put_item(client, settings, MAS_A, item)
    with caplog.at_level(logging.DEBUG):
        limits = await resolver.resolve(client, "s1", [])
    assert server_limits(limits) == (50, 10, 3, 60)
    assert (limits.source, limits.reason) == ("application", "item")


@pytest.mark.parametrize(
    "failure",
    [httpx.Response(500), httpx.ConnectError("down"), httpx.ReadTimeout("slow")],
)
async def test_an_unreachable_store_gives_the_server_values_and_never_raises(failure):
    store = FakeStore()
    store.application_ids["s1"] = MAS_A
    resolver, client, metrics, _ = build(store)
    store.fail_read = failure
    limits = await resolver.resolve(client, "s1", [])
    assert server_limits(limits) == (1000, 100, 3, 600)
    assert (limits.source, limits.reason) == ("server", "store_unreachable")
    assert count(metrics, "server", "store_unreachable") == 1


async def test_a_read_that_hangs_ends_at_the_check_timeout():
    store = FakeStore()
    store.application_ids["s1"] = MAS_A
    resolver, client, _, _ = build(store, check_timeout_seconds=0.05)

    async def hang(*args, **kwargs):
        await asyncio.sleep(5)

    client.list_store_items = hang  # type: ignore[method-assign]
    limits = await asyncio.wait_for(resolver.resolve(client, "s1", []), 2)
    assert limits.reason == "store_unreachable"


async def test_an_unexpected_error_is_a_fallback_not_an_exception(monkeypatch):
    store = FakeStore()
    store.application_ids["s1"] = MAS_A
    resolver, client, metrics, _ = build(store)

    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr("ioc_radar.session_settings.parse_stored", boom)
    await put_item(client, build(store)[3], MAS_A, ITEM)
    limits = await resolver.resolve(client, "s1", [])
    assert limits.reason == "store_unreachable"
    assert count(metrics, "server", "store_unreachable") == 1


async def test_a_failed_application_lookup_gives_none_and_a_later_success_resolves():
    store = FakeStore()
    store.application_ids["s1"] = MAS_A
    resolver, client, metrics, settings = build(store)
    await put_item(client, settings, MAS_A, ITEM)
    store.fail_spans = httpx.Response(500)
    assert await resolver.resolve(client, "s1", []) is None
    assert total(metrics) == 0  # nothing is counted until the limits are fixed
    store.fail_spans = None
    assert server_limits(await resolver.resolve(client, "s1", [])) == (50, 10, 9, 60)
    assert total(metrics) == 1


# ---- once per session (FR-009) ----


async def test_the_lookup_and_the_read_happen_once_for_a_session():
    store = FakeStore()
    store.application_ids["s1"] = MAS_A
    resolver, client, _, settings = build(store)
    await put_item(client, settings, MAS_A, ITEM)
    store.requests.clear()
    store.span_requests.clear()
    await resolver.resolve(client, "s1", [])
    assert len(store.span_requests) == 1
    assert len([r for r in store.requests if r.method == "GET"]) == 1


# ---- User Story 3: logs and metrics ----


async def test_every_outcome_but_item_logs_one_line_with_ids_only(caplog):
    store = FakeStore()
    store.application_ids.update({"s1": MAS_A})
    resolver, client, _, settings = build(store)
    await put_item(client, settings, MAS_A, {**ITEM, "events_page_size": "SECRET-VALUE"})
    with caplog.at_level(logging.INFO, logger="ioc_radar.session_settings"):
        await resolver.resolve(client, "s1", [])
        await resolver.resolve(client, "s2", [])  # a session with no application id
    lines = [r.getMessage() for r in caplog.records if r.name == "ioc_radar.session_settings"]
    assert len(lines) == 2
    assert f"session='s1' application='{MAS_A}' source=mixed reason=invalid_value" in lines[0]
    assert "events_page_size" in lines[0]
    assert "session='s2' application=None source=server reason=no_application" in lines[1]
    assert "SECRET-VALUE" not in "".join(lines)


async def test_an_item_outcome_logs_at_debug_only(caplog):
    store = FakeStore()
    store.application_ids["s1"] = MAS_A
    resolver, client, _, settings = build(store)
    await put_item(client, settings, MAS_A, ITEM)
    with caplog.at_level(logging.INFO, logger="ioc_radar.session_settings"):
        await resolver.resolve(client, "s1", [])
    assert [r for r in caplog.records if r.name == "ioc_radar.session_settings"] == []


async def test_the_unreachable_reason_is_a_status_code_or_class_name_only(caplog):
    store = FakeStore()
    store.application_ids["s1"] = MAS_A
    resolver, client, _, _ = build(store)
    store.fail_read = httpx.Response(503, text="SECRET-BODY")
    with caplog.at_level(logging.INFO, logger="ioc_radar.session_settings"):
        await resolver.resolve(client, "s1", [])
    text = " ".join(r.getMessage() for r in caplog.records)
    assert "HTTP 503" in text and "SECRET-BODY" not in text


async def test_no_session_or_application_id_is_a_metric_label():
    store = FakeStore()
    store.application_ids["s1"] = MAS_A
    resolver, client, metrics, settings = build(store)
    await put_item(client, settings, MAS_A, ITEM)
    await resolver.resolve(client, "s1", [])
    text = generate_latest(metrics.registry).decode()
    assert MAS_A not in text and "s1" not in text.replace("session_settings", "")


# ---- the always-block list (specs/2026-12-18-evaluate-agent-verdict, US4) ----


async def test_the_session_copies_the_applications_agent_list():
    store = FakeStore()
    store.application_ids["s1"] = MAS_A
    resolver, client, _, settings = build(store, always_block_agents=["from-server"])
    await put_item(client, settings, MAS_A, {**ITEM, "always_block_agents": ["a", "b"]})
    limits = await resolver.resolve(client, "s1", [])
    assert limits.always_block_agents == frozenset({"a", "b"})
    assert isinstance(limits.always_block_agents, frozenset)


async def test_an_item_without_the_field_takes_the_server_list_without_complaint(caplog):
    store = FakeStore()
    store.application_ids["s1"] = MAS_A
    resolver, client, metrics, settings = build(store, always_block_agents=["from-server"])
    await put_item(client, settings, MAS_A, ITEM)
    with caplog.at_level(logging.INFO):
        limits = await resolver.resolve(client, "s1", [])
    assert limits.always_block_agents == frozenset({"from-server"})
    assert (limits.source, limits.reason) == ("application", "item")
    assert "invalid" not in caplog.text


async def test_an_unusable_list_falls_back_per_field_and_never_logs_its_value(caplog):
    store = FakeStore()
    store.application_ids["s1"] = MAS_A
    resolver, client, metrics, settings = build(store, always_block_agents=["from-server"])
    await put_item(client, settings, MAS_A, {**ITEM, "always_block_agents": "SECRET-AGENT"})
    with caplog.at_level(logging.INFO):
        limits = await resolver.resolve(client, "s1", [])
    assert limits.always_block_agents == frozenset({"from-server"})
    assert server_limits(limits) == (50, 10, 9, 60)  # the other fields still apply
    assert (limits.source, limits.reason) == ("mixed", "invalid_value")
    assert "always_block_agents" in caplog.text and "SECRET-AGENT" not in caplog.text


async def test_no_application_gives_the_server_list():
    store = FakeStore()
    resolver, client, _, _ = build(store, always_block_agents=["from-server"])
    limits = await resolver.resolve(client, "s1", [])
    assert limits.always_block_agents == frozenset({"from-server"})
    assert limits.source == "server"
