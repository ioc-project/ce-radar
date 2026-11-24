#  Copyright (c) 2026 Cisco Systems, Inc. and its affiliates
#  SPDX-License-Identifier: Apache-2.0
"""input / state / output items and the read of a state item (specs/008 R7, specs/010).

The store identifies an item by (namespace, key): the namespace names the kind of item and the
key is the session id, so every session has its own item of each kind."""

import json
from uuid import UUID

import httpx
import pytest
from oxp_client import Client

from ioc_ce_security_detections.config import Settings
from ioc_ce_security_detections.store import (
    STORE_NAMESPACE,
    append_history,
    build_item,
    item_namespace,
    read_item,
    read_state_item,
    write_item,
)

CE_ID = "bbb8abd7-982b-4d07-908d-bc0204930d30"
TRACE = "0123456789abcdef0123456789abcdef"


def settings() -> Settings:
    return Settings(_env_file=None, oxp_api_base_url="http://oxp.test:8000")


def make_client(handler) -> Client:
    return Client(
        base_url="http://oxp.test:8000",
        raise_on_unexpected_status=False,
        httpx_args={"transport": httpx.MockTransport(handler)},
    )


def item(value, timestamp="2026-01-01T00:00:00Z"):
    return {
        "ce_id": CE_ID,
        "namespace": item_namespace("state"),
        "key": "s1",
        "value": value,
        "timestamp": timestamp,
    }


@pytest.mark.parametrize("kind", ["input", "state", "output", "history"])
def test_items_carry_namespace_ce_id_session_and_trace_but_no_mas_id(kind):
    body = build_item(CE_ID, "s1", kind, {"a": 1}, TRACE).to_dict()
    assert body["namespace"] == f"{STORE_NAMESPACE}.{kind}"  # the kind is in the namespace
    assert body["key"] == "s1"  # the key is the session id, unchanged
    assert UUID(body["ce_id"]) == UUID(CE_ID)
    assert body["value"] == {"a": 1}
    assert body["metadata"] == {"session_id": "s1", "trace_id": TRACE}


def test_an_item_without_a_trace_id_has_only_the_session_id():
    body = build_item(CE_ID, "s1", "input", {}, None).to_dict()
    assert body["metadata"] == {"session_id": "s1"}


def test_an_unknown_kind_is_rejected_so_a_typo_never_writes_to_a_namespace_of_its_own():
    with pytest.raises(ValueError):
        build_item(CE_ID, "s1", "outputs", {}, None)
    with pytest.raises(ValueError):
        item_namespace("")


def test_a_non_uuid_ce_id_is_rejected():
    with pytest.raises(ValueError):
        build_item("late-id", "s1", "state", {}, None)


async def test_write_item_posts_the_body_and_reports_success():
    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        return httpx.Response(200, json=item({}))

    client = make_client(handler)
    reason = await write_item(client, settings(), build_item(CE_ID, "s1", "input", {"x": 1}, None))
    assert reason is None
    assert seen[0]["namespace"] == "ioc.ce.security-detections.input"
    assert seen[0]["key"] == "s1" and seen[0]["value"] == {"x": 1}


@pytest.mark.parametrize(
    ("response", "expected"),
    [
        (httpx.Response(500), "HTTP 500"),
        (httpx.Response(422, json={"detail": []}), "HTTP 422"),
        (httpx.ConnectError("secret-host"), "connection error: ConnectError"),
    ],
)
async def test_write_item_failure_reasons_are_codes_or_class_names(response, expected):
    def handler(request):
        if isinstance(response, Exception):
            raise response
        return response

    reason = await write_item(
        make_client(handler), settings(), build_item(CE_ID, "s1", "output", {}, None)
    )
    assert reason == expected


async def test_read_asks_for_the_state_namespace_and_the_session_id_as_key():
    seen = []

    def handler(request):
        seen.append(dict(request.url.params))
        return httpx.Response(200, json=[])

    await read_state_item(make_client(handler), settings(), CE_ID, "s1")
    assert seen == [
        {
            "ce_id": CE_ID,
            "namespace": "ioc.ce.security-detections.state",
            "key": "s1",
            "metadata.session_id": "s1",  # the client's wire name for metadata_session_id
        }
    ]


async def test_an_empty_list_means_no_prior_state():
    read = await read_state_item(
        make_client(lambda r: httpx.Response(200, json=[])), settings(), CE_ID, "s1"
    )
    assert read.value is None and read.reason is None


async def test_several_items_return_the_newest_by_timestamp():
    items = [
        item({"n": 2}, "2026-01-02T00:00:00Z"),
        item({"n": 3}, "2026-01-03T00:00:00Z"),
        item({"n": 1}, "2026-01-01T00:00:00Z"),
    ]
    read = await read_state_item(
        make_client(lambda r: httpx.Response(200, json=items)), settings(), CE_ID, "s1"
    )
    assert read.value == {"n": 3}


async def test_equal_timestamps_take_the_last_in_insertion_order():
    items = [item({"n": 1}), item({"n": 2})]
    read = await read_state_item(
        make_client(lambda r: httpx.Response(200, json=items)), settings(), CE_ID, "s1"
    )
    assert read.value == {"n": 2}


@pytest.mark.parametrize(
    ("response", "expected"),
    [
        (httpx.Response(503), "HTTP 503"),
        (httpx.Response(404), "HTTP 404"),
        (httpx.ReadTimeout("slow"), "timeout after 10s"),
        (httpx.ConnectError("secret-host"), "connection error: ConnectError"),
    ],
)
async def test_a_failed_read_is_a_reason_not_a_missing_state(response, expected):
    def handler(request):
        if isinstance(response, Exception):
            raise response
        return response

    read = await read_state_item(make_client(handler), settings(), CE_ID, "s1")
    assert read.value is None and read.reason == expected


async def test_an_old_envelope_state_is_returned_unchanged_for_the_service_to_judge():
    old = {"schema_version": "belief-rogue-detector-state/v12", "observed": 2}
    item = {
        "ce_id": CE_ID,
        "namespace": item_namespace("state"),
        "key": "s1",
        "value": old,
        "timestamp": "2026-01-01T00:00:00Z",
    }
    read = await read_state_item(
        make_client(lambda request: httpx.Response(200, json=[item])), settings(), CE_ID, "s1"
    )
    assert read.reason is None and read.value == old


# --- history (specs/011) ---


def test_the_history_namespace_and_an_array_value():
    assert item_namespace("history") == "ioc.ce.security-detections.history"
    body = build_item(CE_ID, "s1", "history", [{"r": 1}, {"r": 2}], TRACE).to_dict()
    assert body["namespace"] == "ioc.ce.security-detections.history"
    assert body["key"] == "s1"
    assert body["value"] == [{"r": 1}, {"r": 2}]
    assert body["metadata"] == {"session_id": "s1", "trace_id": TRACE}
    assert UUID(body["ce_id"]) == UUID(CE_ID)


@pytest.mark.parametrize("kind", ["input", "state", "output", "history"])
async def test_read_item_asks_for_the_namespace_of_the_kind_and_the_session_id(kind):
    seen = []

    def handler(request):
        seen.append(dict(request.url.params))
        return httpx.Response(200, json=[])

    read = await read_item(make_client(handler), settings(), CE_ID, "s1", kind)
    assert read.found is False and read.value is None and read.reason is None
    assert seen == [
        {
            "ce_id": CE_ID,
            "namespace": f"ioc.ce.security-detections.{kind}",
            "key": "s1",
            "metadata.session_id": "s1",
        }
    ]


async def test_read_item_returns_a_found_value_even_when_it_is_falsy():
    items = [item([], "2026-01-01T00:00:00Z")]
    read = await read_item(
        make_client(lambda r: httpx.Response(200, json=items)), settings(), CE_ID, "s1", "history"
    )
    assert read.found is True and read.value == [] and read.reason is None


async def test_read_item_returns_the_newest_of_several():
    items = [item({"n": 2}, "2026-01-02T00:00:00Z"), item({"n": 1}, "2026-01-01T00:00:00Z")]
    read = await read_item(
        make_client(lambda r: httpx.Response(200, json=items)), settings(), CE_ID, "s1", "output"
    )
    assert read.value == {"n": 2}


@pytest.mark.parametrize(
    ("response", "expected"),
    [
        (httpx.Response(500), "HTTP 500"),
        (httpx.ReadTimeout("slow"), "timeout after 10s"),
        (httpx.ConnectError("secret-host"), "connection error: ConnectError"),
    ],
)
async def test_read_item_failure_is_a_reason_not_a_missing_item(response, expected):
    def handler(request):
        if isinstance(response, Exception):
            raise response
        return response

    read = await read_item(make_client(handler), settings(), CE_ID, "s1", "history")
    assert read.found is False and read.reason == expected


@pytest.mark.parametrize(
    ("history", "limit", "expected"),
    [
        (None, 3, ["new"]),
        ([], 3, ["new"]),
        (["a"], 3, ["a", "new"]),
        (["a", "b"], 3, ["a", "b", "new"]),
        (["a", "b", "c"], 3, ["b", "c", "new"]),
        (["a", "b", "c", "d", "e"], 2, ["e", "new"]),
        (["a", "b"], 1, ["new"]),
        ({"not": "a list"}, 3, ["new"]),
        ("text", 3, ["new"]),
    ],
)
def test_append_history_keeps_the_newest_entries_oldest_first(history, limit, expected):
    assert append_history(history, "new", limit) == expected


def test_append_history_never_changes_its_input():
    history = ["a", "b"]
    append_history(history, "c", 5)
    assert history == ["a", "b"]
