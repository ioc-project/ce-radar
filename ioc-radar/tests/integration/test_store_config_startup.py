#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""Start-up against a fake SCOPE: ``default`` is written, adopted or left alone, and an
unreachable store never stops the start (US1; SC-001, SC-002, SC-004)."""

import logging

import httpx
import pytest

from ioc_radar.config import Settings
from ioc_radar.store import item_namespace
from ioc_radar.store_config import (
    DEFAULT_ENFORCEMENT,
    SERVER_FIELDS,
    ServerConfig,
    resolve_startup_settings,
)
from tests.fake_scope import FakeScope

CE_ID = "bbb8abd7-982b-4d07-908d-bc0204930d30"
NS = item_namespace("config")


def startup(**overrides) -> Settings:
    return Settings(_env_file=None, scope_api_base_url="http://scope.test:8000", **overrides)


def default_item(scope: FakeScope) -> dict | None:
    return next((i for i in scope.stored if i["namespace"] == NS and i["key"] == "default"), None)


async def resolve(scope: FakeScope, settings: Settings, ce_id: str | None = CE_ID):
    return await resolve_startup_settings(settings, ce_id, transport=httpx.MockTransport(scope))


async def test_an_empty_store_gets_default_with_all_nine_startup_values():
    scope = FakeScope()
    settings = startup(check_interval_seconds=12, state_cache_max_mib=64)
    result = await resolve(scope, settings)
    item = default_item(scope)
    assert item is not None and item["ce_id"] == CE_ID
    assert set(item["value"]) == {*SERVER_FIELDS, "enforcement"}
    assert item["value"] == {
        **ServerConfig.from_settings(settings).model_dump(),
        "enforcement": DEFAULT_ENFORCEMENT,
    }
    assert result.settings == settings and result.status == "published"


async def test_a_stored_default_overrides_the_environment_and_is_not_overwritten():
    scope = FakeScope()
    await resolve(scope, startup(check_interval_seconds=12))
    stored = dict(default_item(scope)["value"], check_interval_seconds=3, events_page_size=50)
    scope.stored[0]["value"] = stored
    writes = len(scope.writes)

    result = await resolve(scope, startup(check_interval_seconds=99, events_page_size=10))

    assert result.settings.check_interval_seconds == 3
    assert result.settings.events_page_size == 50
    assert result.status == "stored"
    assert len(scope.writes) == writes  # nothing written
    assert default_item(scope)["value"] == stored


async def test_a_partial_default_is_completed_in_the_store():
    scope = FakeScope()
    scope.stored.append(
        {
            "ce_id": CE_ID,
            "namespace": NS,
            "key": "default",
            "value": {"check_interval_seconds": 3},
            "timestamp": "2026-01-01T00:00:00Z",
        }
    )
    result = await resolve(scope, startup(max_ended_sessions=9))
    assert result.settings.check_interval_seconds == 3
    assert result.settings.max_ended_sessions == 9
    value = default_item(scope)["value"]
    assert value["check_interval_seconds"] == 3 and value["max_ended_sessions"] == 9
    assert set(SERVER_FIELDS) <= set(value)
    assert result.status == "completed"


async def test_an_invalid_value_is_not_used_logged_by_name_or_rewritten(caplog):
    scope = FakeScope()
    bad = dict(ServerConfig.from_settings(startup()).model_dump(), check_interval_seconds=-5)
    scope.stored.append(
        {
            "ce_id": CE_ID,
            "namespace": NS,
            "key": "default",
            "value": bad,
            "timestamp": "2026-01-01T00:00:00Z",
        }
    )
    with caplog.at_level("WARNING"):
        result = await resolve(scope, startup(check_interval_seconds=7))
    assert result.settings.check_interval_seconds == 7
    assert default_item(scope)["value"] == bad
    assert any("check_interval_seconds" in r.getMessage() for r in caplog.records)
    assert "-5" not in caplog.text


@pytest.mark.parametrize(
    "failure",
    [
        httpx.Response(500),
        httpx.Response(401),
        httpx.ConnectError("boom"),
        httpx.ReadTimeout("slow"),
    ],
)
async def test_an_unreachable_store_never_stops_the_start(failure):
    scope = FakeScope()
    scope.fail_store = failure
    settings = startup(check_interval_seconds=12)
    result = await resolve(scope, settings)
    assert result.settings == settings
    assert result.status == "unreachable" and result.reason


async def test_without_a_ce_id_the_startup_settings_are_used():
    scope = FakeScope()
    settings = startup()
    result = await resolve(scope, settings, ce_id=None)
    assert result.settings == settings and result.status == "unreachable"
    assert scope.store_reads == 0


async def test_a_failed_write_still_starts_with_the_startup_settings():
    scope = FakeScope()
    scope.store_response = httpx.Response(503)
    result = await resolve(scope, startup())
    assert result.status == "unreachable" and result.reason == "HTTP 503"


async def test_an_unusable_blocking_rule_is_logged_by_name_and_left_as_stored(caplog):
    scope = FakeScope()
    bad = {
        **ServerConfig.from_settings(startup()).model_dump(),
        "enforcement": {"block_verdicts": ["benign"]},
    }
    scope.stored.append(
        {
            "ce_id": CE_ID,
            "namespace": NS,
            "key": "default",
            "value": bad,
            "timestamp": "2026-01-01T00:00:00Z",
        }
    )
    with caplog.at_level(logging.WARNING):
        result = await resolve(scope, startup())
    assert result.status == "stored" and not scope.writes
    assert default_item(scope)["value"] == bad
    assert "enforcement" in caplog.text and "benign" not in caplog.text
