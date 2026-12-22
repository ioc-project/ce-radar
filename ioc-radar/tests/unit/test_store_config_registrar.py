#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""One configuration item per application (MAS id), created from ``default`` (US2; FR-009
to FR-012)."""

import asyncio
import logging

import httpx
import pytest

from ioc_radar.config import Settings
from ioc_radar.scope_api import ScopeApi
from ioc_radar.store import item_namespace
from ioc_radar.store_config import (
    APPLICATION_FIELDS,
    DEFAULT_ENFORCEMENT,
    ApplicationConfig,
    ApplicationConfigRegistrar,
    ServerConfig,
)
from tests.fake_scope import FakeScope

CE_ID = "bbb8abd7-982b-4d07-908d-bc0204930d30"
NS = item_namespace("config")
EIGHT = set(APPLICATION_FIELDS)


def startup(**overrides) -> Settings:
    return Settings(_env_file=None, scope_api_base_url="http://scope.test:8000", **overrides)


def make(settings: Settings | None = None):
    scope = FakeScope()
    settings = settings or startup()
    client = ScopeApi("http://scope.test:8000", 5.0, transport=httpx.MockTransport(scope))
    return ApplicationConfigRegistrar(settings), scope, client


def put(scope: FakeScope, key: str, value, **extra) -> None:
    scope.stored.append(
        {
            "ce_id": CE_ID,
            "namespace": NS,
            "key": key,
            "value": value,
            "timestamp": "2026-01-01T00:00:00Z",
            **extra,
        }
    )


def entry(scope: FakeScope, key: str) -> dict | None:
    return next((i for i in scope.stored if i["namespace"] == NS and i["key"] == key), None)


async def test_a_new_application_gets_the_seven_values_of_the_stored_default():
    registrar, scope, client = make()
    put(
        scope,
        "default",
        dict(ServerConfig.from_settings(startup()).model_dump(), events_page_size=77),
    )
    assert await registrar.ensure(client, CE_ID, "mas-1") is True
    item = entry(scope, "mas-1")
    assert set(item["value"]) == EIGHT | {"enforcement"}
    assert item["value"]["events_page_size"] == 77
    assert item["metadata"] == {"mas_id": "mas-1"}
    assert item["ce_id"] == CE_ID


async def test_an_edit_of_default_after_start_reaches_the_next_new_application():
    registrar, scope, client = make()
    put(scope, "default", ServerConfig.from_settings(startup()).model_dump())
    await registrar.ensure(client, CE_ID, "mas-1")
    scope.stored[0]["value"] = dict(scope.stored[0]["value"], check_interval_seconds=2)
    await registrar.ensure(client, CE_ID, "mas-2")
    assert entry(scope, "mas-1")["value"]["check_interval_seconds"] == 30
    assert entry(scope, "mas-2")["value"]["check_interval_seconds"] == 2


async def test_without_a_readable_default_the_effective_settings_are_used():
    registrar, scope, client = make(startup(max_ended_sessions=9))
    assert await registrar.ensure(client, CE_ID, "mas-1") is True  # no default stored at all
    assert entry(scope, "mas-1")["value"] == {
        **ApplicationConfig.from_settings(startup(max_ended_sessions=9)).model_dump(),
        "enforcement": DEFAULT_ENFORCEMENT,
    }


async def test_an_unusable_value_in_default_falls_back_to_the_effective_one():
    registrar, scope, client = make(startup(events_page_size=40))
    bad = dict(ServerConfig.from_settings(startup()).model_dump(), events_page_size=1)
    put(scope, "default", bad)
    await registrar.ensure(client, CE_ID, "mas-1")
    assert entry(scope, "mas-1")["value"]["events_page_size"] == 40


async def test_an_existing_entry_is_left_untouched_even_when_edited():
    registrar, scope, client = make()
    put(scope, "mas-1", {"check_interval_seconds": 1, "note": "operator"})
    assert await registrar.ensure(client, CE_ID, "mas-1") is True
    assert scope.writes == []
    assert entry(scope, "mas-1")["value"] == {"check_interval_seconds": 1, "note": "operator"}


async def test_repeat_and_concurrent_calls_write_once():
    registrar, scope, client = make()
    await asyncio.gather(*(registrar.ensure(client, CE_ID, "mas-1") for _ in range(20)))
    await registrar.ensure(client, CE_ID, "mas-1")
    assert len([w for w in scope.writes if w["key"] == "mas-1"]) == 1


async def test_a_second_instance_after_a_restart_does_not_overwrite():
    first, scope, client = make()
    await first.ensure(client, CE_ID, "mas-1")
    scope.stored[0]["value"] = {"check_interval_seconds": 5}  # the operator edits it
    second = ApplicationConfigRegistrar(startup())  # a restart: nothing remembered
    await second.ensure(client, CE_ID, "mas-1")
    assert entry(scope, "mas-1")["value"] == {"check_interval_seconds": 5}


@pytest.mark.parametrize("mas_id", [None, "", "default"])
async def test_no_id_an_empty_id_and_the_reserved_key_create_nothing(mas_id, caplog):
    registrar, scope, client = make()
    with caplog.at_level(logging.INFO):
        assert await registrar.ensure(client, CE_ID, mas_id) is False
    assert scope.writes == [] and scope.store_reads == 0


async def test_an_application_called_default_never_touches_the_server_entry():
    registrar, scope, client = make()
    put(scope, "default", {"check_interval_seconds": 5})
    await registrar.ensure(client, CE_ID, "default")
    assert entry(scope, "default")["value"] == {"check_interval_seconds": 5}
    assert scope.writes == []


@pytest.mark.parametrize("failure", [httpx.Response(500), httpx.ConnectError("x")])
async def test_a_failed_write_is_not_remembered_so_the_next_call_retries(failure, caplog):
    registrar, scope, client = make()
    scope.store_response = failure
    with caplog.at_level(logging.WARNING):
        assert await registrar.ensure(client, CE_ID, "mas-1") is False
    assert "mas-1" not in caplog.text  # the id is not echoed in the failure line
    scope.store_response = None
    scope.stored.clear()
    assert await registrar.ensure(client, CE_ID, "mas-1") is True
    assert entry(scope, "mas-1") is not None


async def test_a_failed_read_creates_nothing_and_retries_later():
    registrar, scope, client = make()
    scope.fail_store = httpx.Response(503)
    assert await registrar.ensure(client, CE_ID, "mas-1") is False
    assert scope.writes == []
    scope.fail_store = None
    assert await registrar.ensure(client, CE_ID, "mas-1") is True


async def test_the_remembered_ids_are_bounded_by_the_mas_id_cache_size():
    registrar, scope, client = make(startup(mas_id_cache_size=2))
    for mas_id in ("a", "b", "c"):
        await registrar.ensure(client, CE_ID, mas_id)
    assert registrar.remembered == 2
    reads = scope.store_reads
    await registrar.ensure(client, CE_ID, "c")  # remembered: no store traffic
    assert scope.store_reads == reads
    await registrar.ensure(client, CE_ID, "a")  # forgotten: read again, entry kept
    assert scope.store_reads > reads
    assert len([w for w in scope.writes if w["key"] == "a"]) == 1


# The blocking rule of a new application (specs/027-config-enforcement, US2).
@pytest.mark.parametrize(
    "rule", [{"block_verdicts": []}, {"block_verdicts": ["suspicious", "malicious"]}]
)
async def test_a_new_application_gets_a_copy_of_the_stored_rule(rule):
    registrar, scope, client = make()
    put(
        scope,
        "default",
        {**ServerConfig.from_settings(startup()).model_dump(), "enforcement": rule},
    )
    await registrar.ensure(client, CE_ID, "mas-1")
    assert entry(scope, "mas-1")["value"]["enforcement"] == rule


async def test_a_change_of_the_general_rule_reaches_only_new_applications():
    registrar, scope, client = make()
    first = {"block_verdicts": ["malicious"]}
    put(
        scope,
        "default",
        {**ServerConfig.from_settings(startup()).model_dump(), "enforcement": first},
    )
    await registrar.ensure(client, CE_ID, "mas-1")
    second = {"block_verdicts": ["suspicious", "malicious"]}
    scope.stored[0]["value"] = dict(scope.stored[0]["value"], enforcement=second)
    await registrar.ensure(client, CE_ID, "mas-2")
    assert entry(scope, "mas-1")["value"]["enforcement"] == first
    assert entry(scope, "mas-2")["value"]["enforcement"] == second


@pytest.mark.parametrize("rule", [None, {"block_verdicts": ["benign"]}])
async def test_no_usable_stored_rule_gives_the_starting_rule(rule):
    registrar, scope, client = make()
    value = ServerConfig.from_settings(startup()).model_dump()
    if rule is not None:
        value["enforcement"] = rule
    put(scope, "default", value)
    await registrar.ensure(client, CE_ID, "mas-1")
    assert entry(scope, "mas-1")["value"]["enforcement"] == DEFAULT_ENFORCEMENT


async def test_an_existing_entry_with_a_rule_is_left_untouched():
    registrar, scope, client = make()
    put(scope, "default", {"enforcement": {"block_verdicts": []}})
    put(scope, "mas-1", {"enforcement": {"block_verdicts": ["malicious"]}})
    assert await registrar.ensure(client, CE_ID, "mas-1") is True
    assert scope.writes == []


async def test_a_new_application_item_takes_the_agent_list_from_the_stored_default():
    registrar, scope, client = make(startup(always_block_agents=["from-env"]))
    put(scope, "default", {"always_block_agents": ["from-store"]})
    await registrar.ensure(client, CE_ID, "app-1")
    (item,) = [i for i in scope.stored if i["key"] == "app-1"]
    assert item["value"]["always_block_agents"] == ["from-store"]
    await client.aclose()


async def test_a_new_application_item_takes_the_environment_list_without_a_stored_default():
    registrar, scope, client = make(startup(always_block_agents=["from-env"]))
    await registrar.ensure(client, CE_ID, "app-1")
    (item,) = [i for i in scope.stored if i["key"] == "app-1"]
    assert item["value"]["always_block_agents"] == ["from-env"]
    await client.aclose()
